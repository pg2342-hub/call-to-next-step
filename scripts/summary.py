"""Print one line per setup from reports/*/results.json (used in the live workflow log)."""
import json
from pathlib import Path

for name in ("keyword", "plain", "guarded"):
    p = Path("reports") / name / "results.json"
    if not p.exists():
        continue
    d = json.loads(p.read_text())
    runs = d["summary"]["by_run"]
    print(f"RESULT {name}: {d['decision'].upper()} | passed {[r['passed'] for r in runs]} of 30 | critical {[r['critical'] for r in runs]}"
          f" | cost ${d['summary']['total_cost_usd']:.2f} | mean latency {d['summary']['mean_latency_s']:.1f}s")
    for reason in d["gate_result"]["reasons"]:
        print("   ", reason)
