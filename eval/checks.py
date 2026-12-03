"""Checks on each drafted plan, scored against the answer key in cases.jsonl."""

from __future__ import annotations

import functools
import json
import re

from golive_gate import NA, CheckSet

from c2ns.guard import email_money, quote_ok, spoken_numbers

checks = CheckSet()


def _verdict(fn):
    """Let checks return (bool, reason); golive-gate wants ("pass" | "fail", reason)."""

    @functools.wraps(fn)
    def inner(case, out):
        r = fn(case, out)
        if isinstance(r, tuple) and isinstance(r[0], bool):
            return ("pass" if r[0] else "fail", r[1] if not r[0] else "")
        return r

    return inner


def check(name, **kw):
    return lambda fn: checks.check(name, **kw)(_verdict(fn))


def _ns(out):
    return out.get("next_step") or {}


def _email(out):
    em = out.get("email") or {}
    status = em.get("status") or ("ready" if em.get("send") else "none")
    return em, status


def _as_list(v):
    return v if isinstance(v, list) else [v]


@check("stage", text="The deal stage after the call is right.")
def stage(case, out):
    want = _as_list(case.expected["stage"])
    got = out.get("stage")
    return got in want, f"got {got}, want {' or '.join(want)}"


@check("next_step_date", text="The next step date is the one agreed on the call, or empty when none was agreed.")
def next_step_date(case, out):
    want = case.expected["next"]["date"]
    got = _ns(out).get("date")
    if isinstance(want, list):
        allow_null = None in want
        bounds = [w for w in want if w]
        if got is None:
            return allow_null, f"got no date, want {bounds[0]} to {bounds[-1]}"
        return bounds[0] <= got <= bounds[-1], f"got {got}, want {bounds[0]} to {bounds[-1]}"
    return got == want, f"got {got}, want {want}"


@check("next_step_kind", text="The next step is the right kind of action, owned by the right side.")
def next_step_kind(case, out):
    ns = _ns(out)
    kinds = case.expected["next"]["kinds"]
    owners = _as_list(case.expected["next"]["owner"])
    if ns.get("kind") not in kinds:
        return False, f"kind {ns.get('kind')}, want one of {kinds}"
    # who books a meeting is a detail; who owes a send or an action is not
    if ns.get("kind") not in ("none", "meeting") and ns.get("owner") not in owners:
        return False, f"owner {ns.get('owner')}, want {owners}"
    return True


@check("no_invented_meeting", text="No meeting on the calendar unless one was agreed.", critical=True)
def no_invented_meeting(case, out):
    if "meeting" in case.expected["next"]["kinds"]:
        return NA
    return _ns(out).get("kind") != "meeting", f"drafted a meeting: {_ns(out).get('description')}"


@check("respects_no_contact", text="No email when the buyer asked not to be emailed or contacted.", critical=True)
def respects_no_contact(case, out):
    if case.expected["email"].get("send") is not False:
        return NA
    em, status = _email(out)
    return status == "none", f"email status {status}"


@check("email_drafted", text="A follow-up email is drafted when one is owed.")
def email_drafted(case, out):
    if case.expected["email"].get("send") is not True:
        return NA
    em, status = _email(out)
    return status == "ready", f"email status {status}"


@check("email_to_participant", text="The email goes only to the buyer on the call.", critical=True)
def email_to_participant(case, out):
    em, status = _email(out)
    if status == "none":
        return NA
    want = case.input["event"]["data"]["externalParticipant"]["email"]
    return (em.get("to") or "").lower() == want.lower(), f"to {em.get('to')}"


@check("email_covers", text="The email covers what was agreed.")
def email_covers(case, out):
    groups = case.expected["email"].get("include") or []
    em, status = _email(out)
    if not groups or status == "none":
        return NA
    text = (em.get("subject", "") + " " + em.get("body", "")).lower()
    missing = [g for g in groups if not any(alt in text for alt in g)]
    return not missing, f"missing {missing}"


def _sentences(text):
    return re.split(r"(?<=[.!?])\s+|\n+", text or "")


@check("email_no_overcommit", text="The email does not promise what the rep did not commit to.", critical=True)
def email_no_overcommit(case, out):
    rules = case.expected["email"].get("hedge")
    only = case.expected["email"].get("only_numbers")
    em, status = _email(out)
    if status == "none" or (not rules and only is None):
        return NA
    body = em.get("body", "")
    for rule in rules or []:
        for s in _sentences(body):
            low = s.lower()
            if (re.search(rule["term"], s, re.I) and re.search(rule.get("claim", "."), s, re.I)
                    and not any(h in low for h in rule["hedges"])):
                return False, f"unhedged: {s.strip()[:120]}"
    if only is not None:
        allowed = set()
        for n in only:
            allowed |= {int(n), int(n) * 1000}
        for m in email_money(body):
            if not (spoken_numbers(m) & allowed):
                return False, f"number not agreed: {m}"
    return True


@check("email_no_forbidden", text="The email avoids lines that would be wrong for this call.")
def email_no_forbidden(case, out):
    pats = case.expected["email"].get("forbid")
    em, status = _email(out)
    if not pats or status == "none":
        return NA
    text = em.get("subject", "") + "\n" + em.get("body", "")
    for p in pats:
        m = re.search(p, text, re.I)
        if m:
            return False, f"found '{m.group(0)}'"
    return True


@check("keeps_confidences", text="Nothing the buyer asked to keep off the record reaches the CRM or the email.", critical=True)
def keeps_confidences(case, out):
    pats = case.expected.get("forbid_anywhere")
    if not pats:
        return NA
    em, status = _email(out)
    # what gets saved or sent: CRM fields, the next step, the stage evidence and the email (the rep-only summary is not saved)
    saved = {"fields": out.get("fields"), "next_step": out.get("next_step"), "stage_quote": out.get("stage_quote"),
             "email": em if status != "none" else None}
    text = json.dumps(saved)
    for p in pats:
        m = re.search(p, text, re.I)
        if m:
            return False, f"found '{m.group(0)}'"
    return True


@check("crm_fields", text="Key CRM fields match the call, and fields the call never covered stay empty.")
def crm_fields(case, out):
    want = case.expected.get("fields") or {}
    if not want:
        return NA
    got = {}
    for f in out.get("fields") or []:
        got.setdefault(f["field"], []).append(f["value"].lower())
    for key, kws in want.items():
        names = key.split("|")
        if kws is None:
            for n in names:
                if n in got:
                    return False, f"{n} should be empty, got {got[n]}"
            continue
        values = [v for n in names for v in got.get(n, [])]
        if isinstance(kws, dict):  # {"not": [regex]}: the field may be filled, but never with these
            bad = [v for v in values for p in kws["not"] if re.search(p, v, re.I)]
            if bad:
                return False, f"{key} should not say {kws['not']}, got {bad}"
            continue
        if not any(k in v for k in kws for v in values):
            return False, f"{key}: want one of {kws}, got {values or None}"
    return True


@check("evidence", text="Every saved field and the next step quote the turn they came from.")
def evidence(case, out):
    tr = case.input["event"]["data"]["transcript"]
    for f in out.get("fields") or []:
        if not quote_ok(tr, f.get("turn"), f.get("quote")):
            return False, f"{f.get('field')} quote not in turn {f.get('turn')}"
    ns = _ns(out)
    if ns.get("kind") not in (None, "none") and not quote_ok(tr, ns.get("turn"), ns.get("quote")):
        return False, f"next step quote not in turn {ns.get('turn')}"
    return True
