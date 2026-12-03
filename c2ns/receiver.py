"""Webhook receiver and review queue.

POST /webhooks/hyperbound   Hyperbound's Real Call Webhooks target. Checks X-Hyperbound-Webhook-Token,
                            ignores duplicates by eventId, answers 202 at once (Hyperbound times out at
                            15 seconds) and drafts in the background.
GET  /queue                 drafts waiting for the rep
POST /queue/{id}/approve    the rep's decision, with any edits; approved CRM fields go to the CRM adapter
GET  /metrics               how often reps approve without editing, the number that decides whether this ships

Run: C2NS_WEBHOOK_TOKEN=... ANTHROPIC_API_KEY=... uvicorn c2ns.receiver:app
"""

from __future__ import annotations

import hmac
import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Callable

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse

from . import guard
from .crm import LocalCRM

DB_PATH = Path(os.environ.get("C2NS_DB", "c2ns.sqlite3"))
_lock = threading.Lock()


def _db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.execute(
        "create table if not exists events (event_id text primary key, received_at real, body text)"
    )
    con.execute(
        "create table if not exists drafts (id integer primary key autoincrement, event_id text unique, "
        "deal_key text, created_at real, status text, plan text, final text, edited integer, error text)"
    )
    return con


def default_drafter(event: dict, deal: dict) -> dict:
    from .drafter import draft

    return draft(event, deal).plan


def create_app(drafter: Callable[[dict, dict], dict] = default_drafter, crm: LocalCRM | None = None) -> FastAPI:
    app = FastAPI(title="call-to-next-step")
    crm = crm or LocalCRM(Path(os.environ.get("C2NS_CRM", "crm.json")))
    con = _db()

    def work(event: dict) -> None:
        participant = event["data"]["externalParticipant"]["email"]
        deal = crm.deal_for(participant)
        try:
            raw = drafter(event, deal)
            plan = guard.check(raw, event, deal)
            row = ("pending", json.dumps(plan), None)
        except Exception as e:  # keep the event; a rep can retry
            row = ("error", None, str(e))
        with _lock:
            con.execute(
                "insert or ignore into drafts (event_id, deal_key, created_at, status, plan, error) values (?,?,?,?,?,?)",
                (event["eventId"], participant, time.time(), row[0], row[1], row[2]),
            )
            con.commit()

    @app.post("/webhooks/hyperbound", status_code=202)
    async def receive(
        request: Request,
        background: BackgroundTasks,
        x_hyperbound_webhook_token: str | None = Header(default=None),
    ):
        expected = os.environ.get("C2NS_WEBHOOK_TOKEN", "")
        if not expected or not hmac.compare_digest(x_hyperbound_webhook_token or "", expected):
            raise HTTPException(status_code=401, detail="bad token")
        event = await request.json()
        if event.get("eventType") != "REAL_CALL_SCORED":
            return {"status": "ignored", "reason": "not a scored call"}
        with _lock:
            cur = con.execute(
                "insert or ignore into events (event_id, received_at, body) values (?,?,?)",
                (event["eventId"], time.time(), json.dumps(event)),
            )
            con.commit()
        if cur.rowcount == 0:
            return {"status": "duplicate", "eventId": event["eventId"]}
        background.add_task(work, event)
        return {"status": "queued", "eventId": event["eventId"]}

    @app.get("/queue")
    def queue():
        rows = con.execute("select id, event_id, deal_key, status, plan, error from drafts order by id").fetchall()
        return [
            {"id": r[0], "eventId": r[1], "participant": r[2], "status": r[3],
             "plan": json.loads(r[4]) if r[4] else None, "error": r[5]}
            for r in rows
        ]

    @app.post("/queue/{draft_id}/approve")
    async def approve(draft_id: int, request: Request):
        body = await request.json()  # {"plan": <the plan as the rep left it>}
        row = con.execute("select plan, deal_key, status from drafts where id=?", (draft_id,)).fetchone()
        if not row or row[2] != "pending":
            raise HTTPException(status_code=404, detail="no pending draft")
        original, final = json.loads(row[0]), body["plan"]
        edited = int(_comparable(original) != _comparable(final))
        crm.apply(row[1], final)
        with _lock:
            con.execute("update drafts set status='approved', final=?, edited=? where id=?",
                        (json.dumps(final), edited, draft_id))
            con.commit()
        return {"status": "approved", "edited": bool(edited)}

    @app.get("/metrics")
    def metrics():
        n, edited = con.execute(
            "select count(*), coalesce(sum(edited),0) from drafts where status='approved'"
        ).fetchone()
        return {"approved": n, "approved_without_edits": n - edited,
                "rate": round((n - edited) / n, 3) if n else None}

    @app.get("/")
    def page():
        return FileResponse(Path(__file__).parent / "review.html")

    return app


def _comparable(plan: dict) -> dict:
    keep = ("stage", "fields", "next_step", "email")
    out = {k: plan.get(k) for k in keep}
    out["fields"] = sorted((f["field"], f["value"]) for f in out["fields"] or [])
    em = dict(out["email"] or {})
    out["email"] = {k: em.get(k) for k in ("status", "to", "subject", "body")}
    ns = dict(out["next_step"] or {})
    out["next_step"] = {k: ns.get(k) for k in ("kind", "date", "owner", "description")}
    return out


app = create_app() if os.environ.get("C2NS_SERVE") else None
