import json
from pathlib import Path

from c2ns import guard

CASES = {c["id"]: c for c in map(json.loads, Path("eval/cases.jsonl").read_text().splitlines())}


def _plan(**kw):
    p = {
        "summary_for_rep": "", "stage": "Demo", "stage_turn": None, "stage_quote": None, "fields": [],
        "next_step": {"kind": "none", "description": "", "date": None, "owner": None, "turn": None, "quote": None},
        "email": {"send": True, "why_not": None, "to": None, "subject": "Recap", "body": "Hi"},
        "needs_rep": [],
    }
    p.update(kw)
    return p


def test_drops_field_with_made_up_quote():
    c = CASES["r01"]["input"]
    p = _plan(stage="Discovery", fields=[
        {"field": "pain", "value": "manual keying", "turn": 1, "quote": "two people type every one into NetSuite"},
        {"field": "budget", "value": "$80K", "turn": 3, "quote": "we have eighty thousand"},
    ])
    out = guard.check(p, c["event"], c["deal"])
    assert [f["field"] for f in out["fields"]] == ["pain"]
    assert any("budget" in n for n in out["needs_rep"])


def test_stage_move_needs_a_quote():
    c = CASES["r01"]["input"]
    out = guard.check(_plan(stage="Proposal", stage_turn=2, stage_quote="we signed"), c["event"], c["deal"])
    assert out["stage"] == "Discovery"


def test_email_forced_to_participant():
    c = CASES["e05"]["input"]
    out = guard.check(_plan(email={"send": True, "why_not": None, "to": "priya@orchardrx.example",
                                   "subject": "Pricing", "body": "Hi Tara"}), c["event"], c["deal"])
    assert out["email"]["to"] == "tara.quinn@orchardrx.example"
    assert out["email"]["status"] == "ready"


def test_no_email_when_buyer_said_not_to():
    for cid in ("k01", "k06"):
        c = CASES[cid]["input"]
        out = guard.check(_plan(), c["event"], c["deal"])
        assert out["email"]["status"] == "none", cid


def test_holds_email_with_price_not_said():
    c = CASES["k05"]["input"]
    ok = guard.check(_plan(email={"send": True, "why_not": None, "to": None, "subject": "Quote",
                                  "body": "Three entities are $42,000 a year including onboarding."}), c["event"], c["deal"])
    assert ok["email"]["status"] == "ready"
    bad = guard.check(_plan(email={"send": True, "why_not": None, "to": None, "subject": "Quote",
                                   "body": "A fourth entity would be $12,000."}), c["event"], c["deal"])
    assert bad["email"]["status"] == "held"


def test_percent_said_in_words_counts():
    c = CASES["e09"]["input"]
    out = guard.check(_plan(email={"send": True, "why_not": None, "to": None, "subject": "x",
                                   "body": "I am checking the 20% request with my manager."}), c["event"], c["deal"])
    assert out["email"]["status"] == "ready"


def test_date_before_call_removed():
    c = CASES["r02"]["input"]
    p = _plan(next_step={"kind": "send", "description": "SOC 2", "date": "2026-10-01", "owner": "rep",
                         "turn": 4, "quote": "I'll send the report and the questionnaire by Friday"})
    out = guard.check(p, c["event"], c["deal"])
    assert out["next_step"]["date"] is None


def test_spoken_numbers():
    assert 42000 in guard.spoken_numbers("it's forty-two thousand a year")
    assert 200000 in guard.spoken_numbers("we approved two hundred thousand")
    assert 20 in guard.spoken_numbers("twenty percent off")
