from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "tests" / "smoke_test_v0940p10_release_integrity.py"

env = os.environ.copy()
env.pop("PYTHONPATH", None)

result = subprocess.run(
    [sys.executable, str(TARGET)],
    cwd=ROOT,
    env=env,
    text=True,
    capture_output=True,
    timeout=30,
    check=False,
)

assert result.returncode == 0, {
    "returncode": result.returncode,
    "stdout": result.stdout,
    "stderr": result.stderr,
}
assert "v0940p10_artifact_checksum" in result.stdout

print(json.dumps({
    "v0940p10_release_integrity_runs_without_pythonpath": "pass",
}, sort_keys=True))
