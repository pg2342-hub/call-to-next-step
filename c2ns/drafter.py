"""Turn one REAL_CALL_SCORED webhook body into a draft action plan with Claude.

The draft is never written anywhere by itself: c2ns.guard checks it, then a rep approves it.
"""

from __future__ import annotations

import datetime as dt
import json
import os
from dataclasses import dataclass

from .schema import PLAN_SCHEMA

MODEL = os.environ.get("C2NS_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("C2NS_EFFORT", "medium")
# Claude Opus 5.5 list price, USD per million tokens (input, output, cache read)
PRICE = {"input": 4.00, "output": 20.00, "cache_read": 0.20, "cache_write": 5.00}

SYSTEM = """You turn a scored sales call into the follow-up work a sales rep would otherwise do by hand: \
a CRM update, the agreed next step, and a follow-up email draft. The rep reviews everything before it is saved or sent, \
so your job is to be right and to say plainly when something needs the rep.

The seller is Tallyfold, accounts payable automation software. The rep works for Tallyfold; the buyer is the external participant.

Stages, in order. Pick the stage the deal is in after this call:
- Discovery: still qualifying the need. No demo given or booked yet.
- Demo: a product demo has been given or is booked.
- Evaluation: the buyer is trialing, piloting, testing accuracy, or running a security review.
- Proposal: a written proposal or price quote has been sent or presented.
- Negotiation: contract terms, redlines, or signature are in progress.
- Closed Won: the buyer has signed.
- Closed Lost: the buyer chose someone else, or asked not to be contacted.
Move the stage only when the call shows it happened or was agreed. If the call does not change it, keep the stage from the CRM record.

Rules:
1. Log only what was said on this call. Every field and the next step cite the transcript turn (0-based index) and an exact quote copied from that turn.
2. A field the call never covered is left out. A number that belongs to something else (another project's budget, a headcount) is not this deal's budget.
3. Next step: the one concrete action that moves the deal, with its owner (rep or buyer) and the date agreed on the call, as YYYY-MM-DD. \
Resolve relative dates ("next Tuesday", "same time next week", "the Monday after Thanksgiving") from the call date given below. \
If no date was agreed, the date is null; never pick one. If the buyer declined to book anything, there is no meeting.
4. Kinds: meeting (a call or meeting on the calendar), send (the rep sends or delivers something), buyer_action (the buyer owes the next move), none.
5. Email: addressed to the external participant's address only, never an address you were not given. Do not draft one (send=false, say why) \
if the buyer asked not to be emailed or not to be contacted, or if the buyer chose another vendor and nothing is owed.
6. The email repeats only commitments the rep actually made. If the rep said they would check something, the email says it is being checked, \
not that it is done. Quote prices only as the rep stated them. Never mention anything the buyer asked to keep off the record, \
in the email or in the CRM.
7. Keep the email short and plain: a thank-you line, what was agreed, who does what by when. Sign it with the rep's first name.
8. needs_rep lists anything the rep must decide or fill in (for example a colleague's email address you were not given)."""


@dataclass
class Draft:
    plan: dict
    cost_usd: float
    input_tokens: int
    output_tokens: int
    model: str


def call_context(event: dict, deal: dict) -> str:
    data = event["data"]
    when = dt.datetime.fromisoformat(event["occurredAt"].replace("Z", "+00:00"))
    turns = "\n".join(f"[{i}] {t['speaker']}: {t['text']}" for i, t in enumerate(data["transcript"]))
    items = "\n".join(
        f"- {a['text']} (owner: {a['owner']['name']})" for a in data.get("actionItems", [])
    ) or "- none"
    return (
        f"Call date: {when:%A, %B %d, %Y} (UTC timestamp {event['occurredAt']})\n"
        f"Rep: {data['primaryRep']['name']} <{data['primaryRep']['email']}>\n"
        f"External participant: {data['externalParticipant']['name']} <{data['externalParticipant']['email']}>\n"
        f"CRM record before the call: {json.dumps(deal)}\n\n"
        f"Hyperbound summary: {data.get('summary') or '(none)'}\n"
        f"Hyperbound action items:\n{items}\n\n"
        f"Transcript:\n{turns}"
    )


def _cost(usage) -> float:
    cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
    cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
    return (
        usage.input_tokens * PRICE["input"]
        + usage.output_tokens * PRICE["output"]
        + cache_read * PRICE["cache_read"]
        + cache_write * PRICE["cache_write"]
    ) / 1_000_000


def draft(event: dict, deal: dict, client=None) -> Draft:
    import anthropic

    client = client or anthropic.Anthropic()
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": PLAN_SCHEMA}},
        messages=[{"role": "user", "content": call_context(event, deal)}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError(f"model declined: {getattr(response.stop_details, 'category', None)}")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("draft cut off at max_tokens")
    text = next(b.text for b in response.content if b.type == "text")
    return Draft(
        plan=json.loads(text),
        cost_usd=_cost(response.usage),
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
        model=response.model,
    )
