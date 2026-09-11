import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "releases/v0.30.2/ZoeOS_v0.30.2_stable_step.json"
EXPECTED_SHA256 = "4e567b49111b46b31a7ee1d62c1c596acf93435ce3c64f83f024b4c4e11170f9"

raw = ARTIFACT.read_bytes()
payload = json.loads(raw.decode("utf-8"))
assert payload["schema"] == "zoeos.stable-step.v1"
assert payload["version"] == "0.30.2"
assert payload["name"] == "Versioned Skill Compatibility Gate"
assert payload["validation"]["implementation_run_number"] == 525
assert payload["validation"]["implementation_result"] == "success"
assert payload["validation"]["release_head_requires_revalidation"] is True

sha256 = hashlib.sha256(raw).hexdigest()
assert sha256 == EXPECTED_SHA256

checksum_line = (ROOT / "releases/v0.30.2/SHA256SUMS.txt").read_text(encoding="utf-8").strip()
assert checksum_line == f"{EXPECTED_SHA256}  ZoeOS_v0.30.2_stable_step.json"

print(json.dumps({
    "v0302_release_artifact_integrity": "pass",
    "v0302_release_artifact_sha256": sha256,
    "v0302_release_checksum_file_matches": "pass"
}, indent=2))
