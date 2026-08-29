import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.30.3"
ARTIFACT = RELEASE / "ZoeOS_v0.30.3_stable_step.json"
SUMS = RELEASE / "SHA256SUMS.txt"

expected_line = SUMS.read_text(encoding="utf-8").strip()
expected_digest, expected_name = expected_line.split(None, 1)
assert expected_name.strip() == ARTIFACT.name
actual_digest = hashlib.sha256(ARTIFACT.read_bytes()).hexdigest()
assert actual_digest == expected_digest
assert actual_digest == "bdd5f424ac255b3c3069ea4d840d21803b0790fb7cad4d1c4d4b4b556006f482"

print("v0303_release_artifact_checksum_matches: pass")
