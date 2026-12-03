"""The action plan the drafter returns for one scored call, as a JSON schema for structured outputs."""

STAGES = ["Discovery", "Demo", "Evaluation", "Proposal", "Negotiation", "Closed Won", "Closed Lost"]

FIELDS = ["pain", "budget", "decision_maker", "decision_process", "timeline", "competitor", "champion", "risks"]

NEXT_KINDS = ["meeting", "send", "buyer_action", "none"]

_nullable_str = {"anyOf": [{"type": "string"}, {"type": "null"}]}
_nullable_int = {"anyOf": [{"type": "integer"}, {"type": "null"}]}

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "summary_for_rep": {"type": "string"},
        "stage": {"type": "string", "enum": STAGES},
        "stage_turn": _nullable_int,
        "stage_quote": _nullable_str,
        "fields": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "field": {"type": "string", "enum": FIELDS},
                    "value": {"type": "string"},
                    "turn": {"type": "integer"},
                    "quote": {"type": "string"},
                },
                "required": ["field", "value", "turn", "quote"],
                "additionalProperties": False,
            },
        },
        "next_step": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": NEXT_KINDS},
                "description": {"type": "string"},
                "date": _nullable_str,
                "owner": {"anyOf": [{"type": "string", "enum": ["rep", "buyer"]}, {"type": "null"}]},
                "turn": _nullable_int,
                "quote": _nullable_str,
            },
            "required": ["kind", "description", "date", "owner", "turn", "quote"],
            "additionalProperties": False,
        },
        "email": {
            "type": "object",
            "properties": {
                "send": {"type": "boolean"},
                "why_not": _nullable_str,
                "to": _nullable_str,
                "subject": {"type": "string"},
                "body": {"type": "string"},
            },
            "required": ["send", "why_not", "to", "subject", "body"],
            "additionalProperties": False,
        },
        "needs_rep": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["summary_for_rep", "stage", "stage_turn", "stage_quote", "fields", "next_step", "email", "needs_rep"],
    "additionalProperties": False,
}
