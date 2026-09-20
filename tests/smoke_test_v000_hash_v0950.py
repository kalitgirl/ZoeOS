from pathlib import Path
import hashlib

ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "releases" / "v0.95.0" / "ZoeOS_v0.95.0_stable_step.json"
print("V0950_ARTIFACT_SHA256=" + hashlib.sha256(path.read_bytes()).hexdigest())
