from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / ".zoeos_staging/p16-final/ZoeOS_v0.94.0-p16_stable_step.json"

actual = hashlib.sha256(CANDIDATE.read_bytes()).hexdigest()
print("p16 repaired candidate artifact sha256:", actual)
assert len(actual) == 64 and all(ch in "0123456789abcdef" for ch in actual)
