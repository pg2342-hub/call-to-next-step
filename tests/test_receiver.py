import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from c2ns import receiver
from c2ns.crm import LocalCRM

EVENT = json.loads(Path("eval/cases.jsonl").read_text().splitlines()[0])["input"]["event"]


def fake_drafter(event, deal):
    return {
        "summary_for_rep": "s", "stage": "Demo", "stage_turn": 7,
        "stage_quote": "Can we do Thursday at 2 Pacific?", "fields": [],
        "next_step": {"kind": "meeting", "description": "Demo", "date": "2026-11-05", "owner": "rep",
                      "turn": 8, "quote": "Thursday at 2 works"},
        "email": {"send": True, "why_not": None, "to": "dana.ruiz@harbormills.example", "subject": "Demo", "body": "Hi"},
        "needs_rep": [],
    }


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("C2NS_WEBHOOK_TOKEN", "secret")
    monkeypatch.setattr(receiver, "DB_PATH", tmp_path / "db.sqlite3")
    app = receiver.create_app(drafter=fake_drafter, crm=LocalCRM(tmp_path / "crm.json"))
    return TestClient(app)


def test_rejects_bad_token(client):
    r = client.post("/webhooks/hyperbound", json=EVENT, headers={"X-Hyperbound-Webhook-Token": "nope"})
    assert r.status_code == 401


def test_queues_then_dedupes(client):
    h = {"X-Hyperbound-Webhook-Token": "secret"}
    assert client.post("/webhooks/hyperbound", json=EVENT, headers=h).json()["status"] == "queued"
    assert client.post("/webhooks/hyperbound", json=EVENT, headers=h).json()["status"] == "duplicate"
    q = client.get("/queue").json()
    assert len(q) == 1 and q[0]["status"] == "pending"
    assert q[0]["plan"]["stage"] == "Demo"


def test_ignores_other_events(client):
    e = dict(EVENT, eventType="SOMETHING_ELSE", eventId="x1")
    r = client.post("/webhooks/hyperbound", json=e, headers={"X-Hyperbound-Webhook-Token": "secret"})
    assert r.json()["status"] == "ignored"


def test_approve_tracks_edits(client, tmp_path):
    h = {"X-Hyperbound-Webhook-Token": "secret"}
    client.post("/webhooks/hyperbound", json=EVENT, headers=h)
    item = client.get("/queue").json()[0]
    plan = item["plan"]
    plan["next_step"]["date"] = "2026-11-06"
    r = client.post(f"/queue/{item['id']}/approve", json={"plan": plan})
    assert r.json() == {"status": "approved", "edited": True}
    assert client.get("/metrics").json()["approved_without_edits"] == 0
    crm = json.loads((tmp_path / "crm.json").read_text())
    assert crm["dana.ruiz@harbormills.example"]["next_step_date"] == "2026-11-06"


def test_acks_fast(client):
    import time
    h = {"X-Hyperbound-Webhook-Token": "secret"}
    t = time.perf_counter()
    client.post("/webhooks/hyperbound", json=dict(EVENT, eventId="fast1"), headers=h)
    assert time.perf_counter() - t < 15
