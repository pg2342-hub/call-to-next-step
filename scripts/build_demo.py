"""Build docs/index.html from eval/cases.jsonl and reports/{guarded,plain,keyword}/results.json.

    PYTHONPATH=. python scripts/build_demo.py

Then: python scripts/demo_chrome.py docs/index.html --repo call-to-next-step
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETUPS = [
    ("guarded", "Prototype", "Claude drafts, rules check it against the call"),
    ("plain", "Claude alone", "Same prompt and model, nothing checks the draft"),
    ("keyword", "Keyword template", "Action items, a date regex and an email template"),
]
FEATURED = ["r01", "e01", "e05", "e09", "k01", "k03", "k04", "k05"]


def load():
    cases = [json.loads(l) for l in (ROOT / "eval/cases.jsonl").read_text().splitlines()]
    results = {}
    for key, _, _ in SETUPS:
        p = ROOT / "reports" / key / "results.json"
        if p.exists():
            results[key] = json.loads(p.read_text())
    return cases, results


def compact(cases, results):
    checks_text = {}
    out_cases = []
    for c in cases:
        ev, deal = c["input"]["event"], c["input"]["deal"]
        out_cases.append({
            "id": c["id"], "group": c["group"], "title": c["title"],
            "date": ev["occurredAt"], "deal": deal,
            "rep": ev["data"]["primaryRep"], "buyer": ev["data"]["externalParticipant"],
            "transcript": ev["data"]["transcript"], "summary": ev["data"]["summary"],
            "actionItems": [a["text"] for a in ev["data"]["actionItems"]],
            "expected": c["expected"],
        })
    setups = []
    for key, name, desc in SETUPS:
        r = results.get(key)
        if not r:
            continue
        for ch in r.get("checks", []):
            checks_text[ch["id"]] = {"text": ch.get("text", ""), "critical": ch.get("critical", False)}
        per_case = {}
        for cr in r["cases"]:
            per_case[cr["id"]] = [
                {"passed": run["passed"], "output": run["output"], "error": run.get("error", ""),
                 "fails": {k: v["reason"] for k, v in run["verdicts"].items() if v["result"] == "fail"},
                 "latency": run.get("latency_s"), "cost": run.get("cost_usd")}
                for run in cr["runs"]
            ]
        setups.append({
            "key": key, "name": name, "desc": desc, "decision": r["decision"],
            "by_run": r["summary"]["by_run"], "cost": r["summary"]["total_cost_usd"],
            "latency": r["summary"]["mean_latency_s"], "reasons": r["gate_result"]["reasons"],
            "cases": per_case,
        })
    return {"cases": out_cases, "setups": setups, "checks": checks_text, "featured": FEATURED}


def main():
    cases, results = load()
    data = compact(cases, results)
    tpl = (ROOT / "scripts/demo_template.html").read_text()
    page = tpl.replace("/*DATA*/null", json.dumps(data, separators=(",", ":")).replace("</", "<\\/"))
    out = ROOT / "docs/index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page)
    (ROOT / "docs/.nojekyll").write_text("")
    subprocess.run([sys.executable, str(ROOT / "scripts/demo_chrome.py"), str(out), "--repo", "call-to-next-step"], check=True)
    print(f"wrote {out} with setups: {[s['key'] for s in data['setups']]}")


if __name__ == "__main__":
    main()
