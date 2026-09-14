from __future__ import annotations

from pathlib import Path
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from zoeos_integration.safe_step_planner import inspect_and_plan

RELEASE = ROOT / "releases" / "v0.94.0-p3"
ARTIFACT = RELEASE / "ZoeOS_v0.94.0-p3_stable_step.json"
CHECKSUMS = RELEASE / "SHA256SUMS.txt"
HEX64 = re.compile(r"^[0-9a-f]{64}$")

payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
assert payload["schema"] == "zoeos.stable-maintenance-step.v1"
assert payload["version"] == "0.94.0-p3"
assert payload["stable_base"]["version"] == "0.94.0-p2"
assert payload["stable_base"]["artifact_sha256"] == "d55adbde346e09e67795b1cec3c87584d74e74073bfb053f1668c476c8880e34"
assert payload["stable_base"]["immutable"] is True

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

plan = inspect_and_plan(
    ROOT,
    "zoeos_integration/STABLE_PUBLICATION_CONTRACT_V0940P3.json",
    "releases/v0.94.0-p2/ZoeOS_v0.94.0-p2_stable_step.json",
    "releases/v0.94.0-p2/SHA256SUMS.txt",
    "zoeos_integration/SAFE_STEP_LEARNING_MEMORY_V0940P3.json",
)
assert plan["status"] == "ready_for_review_only_preparation"
assert plan["candidate"]["version"] == "0.95.0"
assert plan["candidate"]["base_maintenance_version"] == "0.94.0-p2"
assert plan["candidate"]["base_maintenance_sha256"] == payload["stable_base"]["artifact_sha256"]
assert plan["memory_summary"] == {
    "entry_count": 5,
    "success_count": 3,
    "failure_count": 2,
    "latest_sequence": 5,
}
assert plan["authority"] == {
    "may_edit_files": False,
    "may_execute_commands": False,
    "may_merge": False,
    "may_promote": False,
    "may_stage_or_push": False,
}
assert "scan_historical_integrity_tests_for_version_pinning" in plan["required_gates"]
assert plan["learning_hook"]["next_safe_action"] == "prepare_numeric_successor_manifest_for_review"

print(json.dumps({
    "v0940p3_artifact_checksum": "pass",
    "v0940p3_implementation_hashes": "pass",
    "v0940p3_exact_p2_base_binding": "pass",
    "v0940p3_bounded_learning_memory": "pass",
    "v0940p3_review_only_successor_plan": "pass",
    "v0940p3_no_execution_authority": "pass",
}, indent=2))
