"""A small CRM stand-in: deals in a JSON file keyed by the buyer's email.

Swap in a real CRM by implementing deal_for() and apply() against its API.
"""

from __future__ import annotations

import json
from pathlib import Path


class LocalCRM:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.deals = json.loads(self.path.read_text()) if self.path.exists() else {}

    def deal_for(self, email: str) -> dict:
        return self.deals.get(email.lower(), {"name": f"New deal ({email})", "stage": "Discovery",
                                              "amount_usd": None, "close_date": None})

    def apply(self, email: str, plan: dict) -> dict:
        deal = dict(self.deal_for(email))
        deal["stage"] = plan["stage"]
        for f in plan.get("fields") or []:
            deal[f["field"]] = f["value"]
        ns = plan.get("next_step") or {}
        deal["next_step"] = ns.get("description") if ns.get("kind") != "none" else None
        deal["next_step_date"] = ns.get("date")
        self.deals[email.lower()] = deal
        self.path.write_text(json.dumps(self.deals, indent=2))
        return deal
