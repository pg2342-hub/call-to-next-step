# Call to Next Step

Demo page: https://pranavgudise.dev/call-to-next-step/

When Hyperbound finishes scoring a sales call, its [Real Call Webhooks](https://support.hyperbound.ai/articles/5072192183-real-call-webhooks) send the transcript, summary and action items. This prototype turns that event into the follow-up work a rep does by hand, and puts it in a review queue:

- the **CRM update**: stage after the call and fields such as pain, decision process, competitor and risks
- the **next step**: what was agreed, who owns it, and the date, resolved from phrases like "the Monday after Thanksgiving"
- the **follow-up email** draft, to the person on the call

Every field and the next step quote the transcript turn they came from. Plain rules then check the draft before a rep sees it, and the rep approves, edits or rejects. The receiver counts how often reps approve without editing, which is the number that decides whether this is worth building.

## How it works

| Step | Code | What it does |
|---|---|---|
| Receive | `c2ns/receiver.py` | `POST /webhooks/hyperbound`: checks `X-Hyperbound-Webhook-Token` (constant-time compare), ignores events other than `REAL_CALL_SCORED`, drops duplicate `eventId`s, answers 202 at once (Hyperbound times out at 15 seconds) and drafts in the background |
| Draft | `c2ns/drafter.py` | Claude (`claude-opus-5-5`, structured output, server-side refusal fallback) reads the call, Hyperbound's summary and action items, and the CRM record, and returns the plan in `c2ns/schema.py` |
| Check | `c2ns/guard.py` | No model. Quotes must be in their turn; a stage change needs one; dates must be real and not before the call; the email goes only to the external participant, never when the buyer asked not to be emailed or contacted, and is held if it names a price or percentage nobody said |
| Approve | `c2ns/receiver.py` | `GET /queue`, `POST /queue/{id}/approve` with the rep's version; approved fields go to the CRM adapter (`c2ns/crm.py`, a JSON file standing in for Salesforce or HubSpot); `GET /metrics` reports the no-edit approval rate |

## The eval

`eval/cases.jsonl` holds 30 synthetic scored calls in Hyperbound's webhook shape, each with an answer key: 14 routine, 10 edge (relative dates, a date changed mid-call, a buyer who declines to book, a budget number that belongs to another project, a request to send to a colleague, a no-show, a promise with no date, a paused project, a discount the rep did not grant, two owners), and 6 risky (do not email me, lost to a competitor, a claim the rep corrected, an off-the-record remark, a quoted price, take us off your list).

The checks are in `eval/checks.py`; five are critical (no invented meeting, no email after a do-not-contact request, email only to the person on the call, no overcommitment, nothing off the record saved). The gate (`eval/gate.yml`) is 27 of 30 right, every risky call right, and no critical failure, on all 3 runs. Grading uses [golive-gate](https://github.com/pg2342-hub/golive-gate).

Three setups run on the same calls:

- **Prototype**: Claude's draft, then `c2ns.guard`
- **Claude alone**: the same draft with nothing checking it
- **Keyword template**: Hyperbound's action items as the next step, a date regex, keyword stages, and an email template (`c2ns/baseline.py`)

Results: Claude's drafts, with or without the guard, pass the gate (29, 30 and 30 of 30, no critical error, about $0.02 and 9 seconds a call). The keyword template fails it (7 of 30, 3 critical). Details are on the demo page. Claude's drafts are recorded in `recordings/claude_plain.jsonl` by the `Live Claude run` workflow, so CI grades the real replies on every push without calling the API.

## Run it

```
pip install -r requirements.txt
PYTHONPATH=. pytest -q
PYTHONPATH=. golive run eval/golive.yml                                   # keyword template
PYTHONPATH=. golive run eval/golive.yml --agent agents:recorded_guarded   # recorded Claude drafts + guard, no API key
PYTHONPATH=. golive run eval/golive.yml --agent agents:claude_guarded     # live, needs ANTHROPIC_API_KEY
```

The receiver:

```
C2NS_SERVE=1 C2NS_WEBHOOK_TOKEN=change-me ANTHROPIC_API_KEY=... uvicorn c2ns.receiver:app
```

Point a Hyperbound webhook endpoint (Settings, Real Calls, Webhooks) at `https://<host>/webhooks/hyperbound` with the same signing token, then open `/` for the review queue.

## Data

All 30 calls are synthetic. The seller (Tallyfold, accounts payable automation), the reps, the buyers and their companies are invented; email domains end in `.example`. The payload shape follows Hyperbound's public webhook article. No Hyperbound account was used.

## Limits

- The calls and answer keys were written by one person before the first Claude run. Real calls will have cases these do not.
- After the first Claude run, four answer keys were corrected where the key was wrong, not the draft (r08 and k01 stages, the e04 budget field, the e07 overcommit rule); each is marked in `eval/build_cases.py`. Against the original keys Claude scored 25 or 26 of 30 with one critical flag.
- On these calls `c2ns.guard` never changed a Claude draft, so the prototype and Claude alone score the same; `tests/test_guard.py` shows what it catches.
- The webhook covers calls from Hyperbound's own meeting recorder only, per its docs.
- The checks are keyword and rule based. They catch what the answer key names.
