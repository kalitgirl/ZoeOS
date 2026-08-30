import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.30.4"
ARTIFACT = RELEASE / "ZoeOS_v0.30.4_stable_step.json"
SUMS = RELEASE / "SHA256SUMS.txt"
CHANGELOG = RELEASE / "CHANGELOG.md"

expected_line = SUMS.read_text(encoding="utf-8").strip()
expected_digest, expected_name = expected_line.split(None, 1)
assert expected_name.strip() == ARTIFACT.name
actual_digest = hashlib.sha256(ARTIFACT.read_bytes()).hexdigest()
assert actual_digest == expected_digest
assert actual_digest == "b36638bc8281525c23e445158c6d67a4160fa28d7e9322a053c86274ddd04a80"

payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
assert payload["version"] == "0.30.4"
assert payload["stable_lineage_predecessor"] == "0.30.3"
assert payload["validation"]["implementation_result"] == "success"
assert payload["validation"]["artifact_self_claims_unrun_validation"] is False
assert CHANGELOG.is_file()
assert "SelfBuildReadiness" in CHANGELOG.read_text(encoding="utf-8")

print("v0304_release_artifact_checksum_matches: pass")
