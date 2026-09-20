from pathlib import Path
import hashlib

ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "releases" / "v0.94.0-p9" / "ZoeOS_v0.94.0-p9_stable_step.json"
print("V0940P9_ARTIFACT_SHA256=" + hashlib.sha256(path.read_bytes()).hexdigest())
