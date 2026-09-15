from __future__ import annotations

from pathlib import Path
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from zoeos_integration.safe_step_evidence_recorder import build_candidate_update
from zoeos_integration.safe_step_planner import inspect_and_plan
from zoeos_integration.stable_publication_contract import verify_publication_contract

RELEASE = ROOT / "releases" / "v0.94.0-p4"
ARTIFACT = RELEASE / "ZoeOS_v0.94.0-p4_stable_step.json"
CHECKSUMS = RELEASE / "SHA256SUMS.txt"
HEX64 = re.compile(r"^[0-9a-f]{64}$")

payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
assert payload["schema"] == "zoeos.stable-maintenance-step.v1"
assert payload["version"] == "0.94.0-p4"
assert payload["stable_base"]["version"] == "0.94.0-p3"
assert payload["stable_base"]["artifact_sha256"] == "6efc787c22e9c442dd760ceac73a628fadc39260409ca89a105513cfee9f6374"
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

p3_memory = json.loads(
    (ROOT / "zoeos_integration" / "SAFE_STEP_LEARNING_MEMORY_V0940P3.json").read_text(
        encoding="utf-8"
    )
)
recorded_evidence = {
    "evidence_id": "runtime-validation-708-source-snapshot-56",
    "finding": "The fully packaged v0.94.0-p3 exact candidate head e30b70246eb6b2983c2c765372f535137428389e passed ZoeOS runtime validation #708 and source snapshot #56 before merge.",
    "learning_rules": [
        "Record exact packaged-head validation outcomes as bounded evidence before planning the next safe step."
    ],
    "result": "success",
}
receipt = build_candidate_update(p3_memory, recorded_evidence)
expected_memory = json.loads(
    (ROOT / "zoeos_integration" / "SAFE_STEP_LEARNING_MEMORY_V0940P4.json").read_text(
        encoding="utf-8"
    )
)
assert receipt["candidate_memory"] == expected_memory
assert receipt["appended_evidence"]["sequence"] == 6
assert receipt["authority"]["may_persist_memory"] is False
assert receipt["authority"]["may_execute_commands"] is False

publication = verify_publication_contract(
    ROOT, "zoeos_integration/STABLE_PUBLICATION_CONTRACT_V0940P4.json"
)
assert publication["status"] == "verified"
assert publication["maintenance_chain"][-1]["version"] == "0.94.0-p3"
assert publication["maintenance_chain"][-1]["artifact_sha256"] == payload["stable_base"]["artifact_sha256"]

plan = inspect_and_plan(
    ROOT,
    "zoeos_integration/STABLE_PUBLICATION_CONTRACT_V0940P4.json",
    "releases/v0.94.0-p3/ZoeOS_v0.94.0-p3_stable_step.json",
    "releases/v0.94.0-p3/SHA256SUMS.txt",
    "zoeos_integration/SAFE_STEP_LEARNING_MEMORY_V0940P4.json",
)
assert plan["status"] == "ready_for_review_only_preparation"
assert plan["candidate"]["version"] == "0.95.0"
assert plan["candidate"]["base_maintenance_version"] == "0.94.0-p3"
assert plan["memory_summary"] == {
    "entry_count": 6,
    "success_count": 4,
    "failure_count": 2,
    "latest_sequence": 6,
}
assert plan["authority"]["may_execute_commands"] is False
assert plan["authority"]["may_promote"] is False

print(
    json.dumps(
        {
            "v0940p4_artifact_checksum": "pass",
            "v0940p4_implementation_hashes": "pass",
            "v0940p4_exact_p3_base_binding": "pass",
            "v0940p4_evidence_recorder_replay": "pass",
            "v0940p4_publication_contract": "pass",
            "v0940p4_planner_integration": "pass",
            "v0940p4_no_execution_or_persistence_authority": "pass",
        },
        indent=2,
    )
)
