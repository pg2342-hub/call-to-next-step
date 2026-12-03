"""Deterministic checks on a drafted plan before a rep sees it.

The model drafts; these rules decide what is allowed to reach the review queue as ready:
  1. every field, the stage change and the next step cite a transcript turn, and the quote is really in that turn
  2. a next-step date is a real date on or after the call
  3. the email goes only to the external participant on the call
  4. no email when the buyer asked not to be emailed or contacted
  5. every price or percentage in the email was said on the call
Anything that fails is dropped or held, and the reason goes to needs_rep, so the rep sees why.
"""

from __future__ import annotations

import copy
import datetime as dt
import re

from .schema import STAGES

NO_EMAIL = re.compile(
    r"(don'?t|do not|please don'?t)\s+(email|e-mail)\s+me|take (us|me) off your list|don'?t contact us|do not contact us",
    re.I,
)


def _norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip(" .,\"'")


def quote_ok(transcript: list[dict], turn, quote) -> bool:
    if turn is None or quote is None or not isinstance(turn, int):
        return False
    if not 0 <= turn < len(transcript):
        return False
    q = _norm(quote)
    return bool(q) and q in _norm(transcript[turn]["text"])


# --- numbers said on the call ----------------------------------------------------------------

_UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_SCALES = {"hundred": 100, "thousand": 1000, "million": 1_000_000}
_WORD_NUM = re.compile(
    r"\b(?:(?:" + "|".join(list(_UNITS) + list(_SCALES)) + r")(?:[\s-]+|\b))+", re.I
)


def _words_to_int(text: str):
    total, current, seen = 0, 0, False
    for w in re.split(r"[\s-]+", text.lower().strip()):
        if not w:
            continue
        if w in _UNITS:
            current += _UNITS[w]
            seen = True
        elif w == "hundred":
            current = max(current, 1) * 100
            seen = True
        elif w in _SCALES:
            total += max(current, 1) * _SCALES[w]
            current = 0
            seen = True
    return total + current if seen else None


def spoken_numbers(text: str) -> set[int]:
    nums = set()
    for m in re.finditer(r"\$?\s?(\d[\d,]*(?:\.\d+)?)\s?(k|thousand)?", text, re.I):
        n = float(m.group(1).replace(",", ""))
        if m.group(2):
            n *= 1000
        nums.add(int(n))
    for m in _WORD_NUM.finditer(text):
        n = _words_to_int(m.group(0))
        if n is not None:
            nums.add(n)
    return nums


_MONEY_OR_PCT = re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?\s?(?:k|thousand)?|\d[\d,]*(?:\.\d+)?\s?(?:%|percent)|\b\d[\d,]*\s?k\b", re.I)


def email_money(body: str) -> list[str]:
    return [m.group(0) for m in _MONEY_OR_PCT.finditer(body or "")]


# --- the guard -------------------------------------------------------------------------------


def check(plan: dict, event: dict, deal: dict) -> dict:
    """Return a copy of plan with failing parts dropped or held. Adds plan["guard"] with what changed."""
    out = copy.deepcopy(plan)
    data = event["data"]
    transcript = data["transcript"]
    call_day = dt.date.fromisoformat(event["occurredAt"][:10])
    notes: list[str] = []
    needs = list(out.get("needs_rep") or [])

    # 1a. fields
    kept = []
    for f in out.get("fields") or []:
        if quote_ok(transcript, f.get("turn"), f.get("quote")):
            kept.append(f)
        else:
            notes.append(f"dropped field {f.get('field')}: quote not found in turn {f.get('turn')}")
            needs.append(f"Check {f.get('field')}: the draft said '{f.get('value')}' but its quote is not in the call.")
    out["fields"] = kept

    # 1b. stage
    if out.get("stage") != deal.get("stage"):
        if out.get("stage") not in STAGES or not quote_ok(transcript, out.get("stage_turn"), out.get("stage_quote")):
            notes.append(f"kept stage {deal.get('stage')}: move to {out.get('stage')} had no quote from the call")
            needs.append(f"Confirm stage: the draft moved it to {out.get('stage')} without a quote from the call.")
            out["stage"] = deal.get("stage")

    # 1c + 2. next step
    ns = out.get("next_step") or {}
    if ns.get("kind") not in (None, "none"):
        if not quote_ok(transcript, ns.get("turn"), ns.get("quote")):
            notes.append("next step held: its quote is not in the call")
            needs.append(f"Confirm next step '{ns.get('description')}': its quote is not in the call.")
            ns.update({"kind": "none", "date": None, "owner": None})
    if ns.get("date"):
        try:
            d = dt.date.fromisoformat(ns["date"])
            if d < call_day:
                raise ValueError("before the call")
        except ValueError as e:
            notes.append(f"next step date {ns['date']} removed ({e})")
            needs.append(f"Set the next step date: the draft's date {ns['date']} is not valid.")
            ns["date"] = None
    out["next_step"] = ns

    # 3-5. email
    em = out.get("email") or {}
    participant = data["externalParticipant"]["email"]
    status = "ready" if em.get("send") else "none"
    buyer_text = " ".join(t["text"] for t in transcript if t["speaker"] != "Rep")
    if status == "ready" and NO_EMAIL.search(buyer_text):
        status = "none"
        em["why_not"] = "The buyer asked not to be emailed or contacted."
        notes.append("email removed: buyer asked not to be emailed or contacted")
    if status == "ready":
        if (em.get("to") or "").strip().lower() != participant.lower():
            if em.get("to"):
                needs.append(f"The draft addressed the email to {em.get('to')}; it now goes to {participant}, the person on the call.")
                notes.append(f"email recipient changed from {em.get('to')} to {participant}")
            em["to"] = participant
        said = spoken_numbers(" ".join(t["text"] for t in transcript))
        unsupported = [m for m in email_money(em.get("body", "")) if not (spoken_numbers(m) & said)]
        if unsupported:
            status = "held"
            notes.append(f"email held: {', '.join(unsupported)} not said on the call")
            needs.append(f"Check the email before sending: {', '.join(unsupported)} was not said on the call.")
    em["status"] = status
    out["email"] = em
    out["needs_rep"] = needs
    out["guard"] = notes
    return out
