"""The keyword baseline's gate result is part of the story; keep it from drifting silently."""
import subprocess
import sys


def test_keyword_baseline_is_no_go(tmp_path):
    r = subprocess.run([sys.executable, "-m", "golive_gate.cli", "run", "eval/golive.yml", "--runs", "1", "--out", str(tmp_path)],
                       capture_output=True, text=True, env={"PYTHONPATH": ".", "PATH": ""})
    assert "NO-GO" in r.stdout, r.stdout + r.stderr
