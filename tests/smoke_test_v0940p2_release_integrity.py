from __future__ import annotations

from pathlib import Path
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from zoeos_integration.stable_publication_contract import verify_publication_contract

RELEASE = ROOT / "releases" / "v0.94.0-p2"
ARTIFACT = RELEASE / "ZoeOS_v0.94.0-p2_stable_step.json"
CHECKSUMS = RELEASE / "SHA256SUMS.txt"
CONTRACT = "zoeos_integration/STABLE_PUBLICATION_CONTRACT_V0940P2.json"
HEX64 = re.compile(r"^[0-9a-f]{64}$")

payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
assert payload["schema"] == "zoeos.stable-maintenance-step.v1"
assert payload["version"] == "0.94.0-p2"
assert payload["stable_base"]["version"] == "0.94.0-p1"
assert payload["stable_base"]["artifact_sha256"] == "ad6553e9ed8d2ad684e055310fa828b1c53e87ddae1cced90a077666b45229fa"
assert payload["stable_base"]["immutable"] is True
assert payload["numeric_stable_resolver_identity_preserved"] is True

base_artifact = ROOT / payload["stable_base"]["artifact"]
assert base_artifact.is_file()
assert not base_artifact.is_symlink()
assert hashlib.sha256(base_artifact.read_bytes()).hexdigest() == payload["stable_base"]["artifact_sha256"]

parts = CHECKSUMS.read_text(encoding="utf-8").strip().split()
assert len(parts) == 2
expected_digest, checksum_name = parts
assert HEX64.fullmatch(expected_digest)
assert checksum_name == ARTIFACT.name
assert hashlib.sha256(ARTIFACT.read_bytes()).hexdigest() == expected_digest

for relative_path, expected in sorted(payload["implementation_files_sha256"].items()):
    path = ROOT / relative_path
    assert path.is_file(), relative_path
    assert not path.is_symlink(), relative_path
    assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, relative_path

evidence = verify_publication_contract(ROOT, CONTRACT)
assert evidence["status"] == "verified"
assert evidence["numeric_stable"]["version"] == "0.94.0"
assert evidence["numeric_stable"]["artifact_sha256"] == "32665bd5cdea9f4c7a696edb1fe343fb30f33d4083299320050be3528a8b1fe0"
assert evidence["maintenance_count"] == 1
assert evidence["maintenance_chain"][0]["version"] == "0.94.0-p1"
assert evidence["maintenance_chain"][0]["artifact_sha256"] == payload["stable_base"]["artifact_sha256"]
assert evidence["learning_hook"]["next_safe_action"] == "prepare_numeric_successor_contract_candidate_for_review"

authority = payload["authority"]
assert authority == {
    "may_edit_files": False,
    "may_execute_commands": False,
    "may_merge": False,
    "may_promote": False,
    "may_stage_or_push": False,
    "mode": "advisory_inspection_only",
}

print(json.dumps({
    "v0940p2_artifact_checksum": "pass",
    "v0940p2_implementation_hashes": "pass",
    "v0940p2_exact_p1_base_binding": "pass",
    "v0940p2_publication_contract": "pass",
    "v0940p2_numeric_stable_history_preserved": "pass",
    "v0940p2_no_execution_authority": "pass",
}, indent=2))
