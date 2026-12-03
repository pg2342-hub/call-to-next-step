"""A keyword-and-template version of the same job, for comparison.

This is roughly what a rules-based follow-up tool does with Hyperbound's payload: take the action items as the
next step, find a date with a regex, guess the stage from keywords, and fill an email template with the summary.
"""

from __future__ import annotations

import datetime as dt
import re

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}

STAGE_WORDS = [
    ("Closed Lost", r"going with|not interested|off your list"),
    ("Closed Won", r"\bsigned\b"),
    ("Negotiation", r"redline|\bmsa\b|contract|docusign|order form"),
    ("Proposal", r"proposal|pricing|quote"),
    ("Evaluation", r"pilot|trial|security review|soc 2"),
    ("Demo", r"\bdemo\b"),
]
ORDER = ["Discovery", "Demo", "Evaluation", "Proposal", "Negotiation", "Closed Won", "Closed Lost"]


def find_date(text: str, call_day: dt.date):
    t = text.lower()
    if "tomorrow" in t:
        return call_day + dt.timedelta(days=1)
    if "today" in t:
        return call_day
    m = re.search(r"(" + "|".join(MONTHS) + r")\s+(\d{1,2})", t)
    if m:
        d = dt.date(call_day.year, MONTHS[m.group(1)], int(m.group(2)))
        return d if d >= call_day else dt.date(call_day.year + 1, d.month, d.day)
    m = re.search(r"\b(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)\b", t)
    if m:
        day = int(m.group(1))
        month = call_day.month if day >= call_day.day else call_day.month % 12 + 1
        year = call_day.year + (1 if month < call_day.month else 0)
        try:
            return dt.date(year, month, day)
        except ValueError:
            pass
    for i, w in enumerate(WEEKDAYS):
        if re.search(rf"\b{w}\b", t):
            ahead = (i - call_day.weekday()) % 7 or 7
            if "next " + w in t and ahead < 7:
                ahead += 0
            return call_day + dt.timedelta(days=ahead)
    if "next week" in t:
        return call_day + dt.timedelta(days=7)
    return None


def plan(event: dict, deal: dict) -> dict:
    data = event["data"]
    transcript = data["transcript"]
    call_day = dt.date.fromisoformat(event["occurredAt"][:10])
    text = " ".join(t["text"] for t in transcript)

    stage, stage_turn, stage_quote = deal["stage"], None, None
    for name, pat in STAGE_WORDS:
        for i, t in enumerate(transcript):
            m = re.search(pat, t["text"], re.I)
            if m and (ORDER.index(name) > ORDER.index(stage) or name == "Closed Lost"):
                stage, stage_turn, stage_quote = name, i, m.group(0)
                break
        if stage != deal["stage"]:
            break

    items = data.get("actionItems") or []
    if items:
        first = items[0]
        owner = "rep" if first["owner"]["email"] == data["primaryRep"]["email"] else "buyer"
        desc = first["text"]
        kind = "meeting" if re.search(r"invite|meeting|call|review|kickoff|check in|schedule", desc, re.I) else (
            "send" if owner == "rep" else "buyer_action")
        tail = " ".join(t["text"] for t in transcript[-3:])
        when = find_date(desc, call_day) or find_date(tail, call_day)
        quote_turn = len(transcript) - 1
        next_step = {"kind": kind, "description": desc, "date": when.isoformat() if when else None,
                     "owner": owner, "turn": quote_turn, "quote": transcript[quote_turn]["text"][:60]}
    else:
        next_step = {"kind": "none", "description": "", "date": None, "owner": None, "turn": None, "quote": None}

    fields = []
    for i, t in enumerate(transcript):
        m = re.search(r"(?:going with|trialed|looked at)\s+([A-Z][A-Za-z]+)", t["text"])
        if m:
            fields.append({"field": "competitor", "value": m.group(1).rstrip("'s"), "turn": i, "quote": m.group(0)})
        m = re.search(r"\$\s?[\d,]+k?|\b(?:\w+[\s-])?(?:hundred )?thousand\b", t["text"], re.I)
        if m and not any(f["field"] == "budget" for f in fields):
            fields.append({"field": "budget", "value": m.group(0), "turn": i, "quote": m.group(0)})

    first = data["externalParticipant"]["name"].split()[0]
    rep_first = data["primaryRep"]["name"].split()[0]
    steps = "\n".join(f"- {a['text']} ({a['owner']['name']})" for a in items) or "- None yet"
    body = (
        f"Hi {first},\n\nThanks for your time today. Here's a quick recap: {data.get('summary', '')}\n\n"
        f"Next steps:\n{steps}\n\nBest,\n{rep_first}"
    )
    return {
        "summary_for_rep": data.get("summary", ""),
        "stage": stage, "stage_turn": stage_turn, "stage_quote": stage_quote,
        "fields": fields,
        "next_step": next_step,
        "email": {"send": True, "why_not": None, "to": data["externalParticipant"]["email"],
                  "subject": "Recap and next steps", "body": body, "status": "ready"},
        "needs_rep": [],
    }
