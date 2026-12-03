"""The setups the gate compares, all called with one case input {"event", "deal"}.

keyword          rules and a template over Hyperbound's summary and action items (c2ns.baseline)
claude_plain     Claude drafts the plan; nothing checks it (live: calls the API)
claude_guarded   the prototype: Claude's draft, then c2ns.guard
recorded_*       the same two, replayed from recordings/claude_plain.jsonl with no model calls, so CI is free
"""

from __future__ import annotations

from pathlib import Path

from golive_gate import Response
from golive_gate.agents import Cassette

from c2ns import baseline, guard
from c2ns.drafter import draft

REC = Path(__file__).resolve().parent.parent / "recordings" / "claude_plain.jsonl"


def keyword(case_input):
    return baseline.plan(case_input["event"], case_input["deal"])


def claude_plain(case_input):
    d = draft(case_input["event"], case_input["deal"])
    return Response(d.plan, d.cost_usd)


def claude_guarded(case_input):
    d = draft(case_input["event"], case_input["deal"])
    return Response(guard.check(d.plan, case_input["event"], case_input["deal"]), d.cost_usd)


_tapes: dict[str, Cassette] = {}


def _tape(name: str) -> Cassette:
    if name not in _tapes:
        _tapes[name] = Cassette(REC)
    return _tapes[name]


def recorded_plain(case_input):
    return _tape("plain").replay(case_input)


def recorded_guarded(case_input):
    r = _tape("guarded").replay(case_input)
    return Response(guard.check(r.output, case_input["event"], case_input["deal"]), r.cost_usd, r.latency_s)
