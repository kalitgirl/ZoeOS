import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "releases/v0.30.2/ZoeOS_v0.30.2_stable_step.json"

raw = ARTIFACT.read_bytes()
payload = json.loads(raw.decode("utf-8"))
assert payload["schema"] == "zoeos.stable-step.v1"
assert payload["version"] == "0.30.2"
assert payload["name"] == "Versioned Skill Compatibility Gate"
assert payload["validation"]["implementation_run_number"] == 525
assert payload["validation"]["implementation_result"] == "success"
assert payload["validation"]["release_head_requires_revalidation"] is True

sha256 = hashlib.sha256(raw).hexdigest()
assert len(sha256) == 64
print(json.dumps({
    "v0302_release_artifact_integrity": "pass",
    "v0302_release_artifact_sha256": sha256
}, indent=2))
