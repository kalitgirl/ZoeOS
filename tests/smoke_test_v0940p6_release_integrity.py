"""Verify the immutable p6 package and recorder/verifier/admission/planner handoff."""
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.verify_stable_artifact import verify
from zoeos_integration.safe_step_evidence_recorder import build_candidate_update
from zoeos_integration.safe_step_evidence_receipt_verifier import verify_candidate_update
from zoeos_integration.safe_step_learning_admission import build_admission_candidate
from zoeos_integration.safe_step_planner import build_plan, inspect_and_plan
from zoeos_integration.stable_publication_contract import verify_publication_contract


def load(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


RELEASE = "releases/v0.94.0-p6/"
ARTIFACT = RELEASE + "ZoeOS_v0.94.0-p6_stable_step.json"
payload = load(ARTIFACT)
assert payload["schema"] == "zoeos.stable-maintenance-step.v1"
assert payload["version"] == "0.94.0-p6"
assert verify(ROOT / ARTIFACT, ROOT / (RELEASE + "SHA256SUMS.txt"))["verified"] is True

base = payload["stable_base"]
assert base == {
    "artifact": "releases/v0.94.0-p5/ZoeOS_v0.94.0-p5_stable_step.json",
    "artifact_sha256": "778d329dfa8f772acecd67adb1e4717f24e6e06b7562f3004e4a92cc6cf3d690",
    "immutable": True,
    "version": "0.94.0-p5",
}
assert hashlib.sha256((ROOT / base["artifact"]).read_bytes()).hexdigest() == base["artifact_sha256"]

for relative, digest in payload["implementation_files_sha256"].items():
    path = ROOT / relative
    assert path.is_file() and not path.is_symlink(), relative
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, relative

manifest = load("zoeos_integration/SAFE_STEP_LEARNING_ADMISSION_MANIFEST.json")
assert manifest["version"] == "0.94.0-p6" and manifest["authority_added"] is False
assert manifest["policy"]["max_input_bytes"] == 2 * 1024 * 1024
for relative, digest in manifest["dependency_files_sha256"].items():
    assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == digest, relative

memory = load(manifest["input_memory"])
receipt = load(manifest["recorded_receipt"])
verification = load(manifest["recorded_verification"])
admission = load(manifest["recorded_admission"])

expected_receipt = build_candidate_update(memory, manifest["recorded_evidence"])
assert receipt == expected_receipt
expected_verification = verify_candidate_update(
    memory,
    manifest["recorded_evidence"],
    receipt,
    expected_memory_fingerprint_sha256=manifest["retained_anchors"]["expected_memory_fingerprint_sha256"],
    expected_receipt_fingerprint_sha256=manifest["retained_anchors"]["expected_receipt_fingerprint_sha256"],
)
assert verification == expected_verification
expected_admission = build_admission_candidate(
    memory,
    manifest["recorded_evidence"],
    receipt,
    verification,
    **manifest["retained_anchors"],
)
assert admission == expected_admission
assert admission["status"] == "ready_for_explicit_persistence_review"
assert all(value is False for value in admission["authority"].values())

candidate = load(manifest["candidate_memory"])
assert candidate == admission["candidate_memory"] == receipt["candidate_memory"]
assert candidate["entries"][:-1] == memory["entries"]
assert candidate["entries"][-1]["sequence"] == 8
assert candidate["entries"][-1]["evidence_id"] == "runtime-validation-710-source-snapshot-58"
assert candidate["entries"][-1]["result"] == "success"

publication = verify_publication_contract(ROOT, manifest["publication_contract"])
assert publication["maintenance_chain"][-1]["version"] == "0.94.0-p5"
assert publication["maintenance_chain"][-1]["artifact_sha256"] == base["artifact_sha256"]
plan = inspect_and_plan(
    ROOT,
    manifest["publication_contract"],
    base["artifact"],
    "releases/v0.94.0-p5/SHA256SUMS.txt",
    manifest["candidate_memory"],
)
assert plan["status"] == "ready_for_review_only_preparation"
assert plan["candidate"]["base_maintenance_version"] == "0.94.0-p5"
assert plan["candidate"]["version"] == "0.95.0"
assert plan["memory_summary"] == {
    "entry_count": 8,
    "success_count": 6,
    "failure_count": 2,
    "latest_sequence": 8,
}

# Synthetic failure proves that admission preserves failure semantics and the
# existing planner still blocks after that failure is represented in memory.
failure = {
    "result": "failure",
    "evidence_id": "synthetic-p6-failure-test-only",
    "finding": "Regression fixture, not a real build outcome.",
    "learning_rules": ["Never turn a verified failure into permission to continue."],
}
failed_receipt = build_candidate_update(candidate, failure)
failed_verification = verify_candidate_update(
    candidate,
    failure,
    failed_receipt,
    expected_memory_fingerprint_sha256=failed_receipt["input_memory_fingerprint_sha256"],
    expected_receipt_fingerprint_sha256=failed_receipt["fingerprint_sha256"],
)
failed_admission = build_admission_candidate(
    candidate,
    failure,
    failed_receipt,
    failed_verification,
    expected_memory_fingerprint_sha256=failed_receipt["input_memory_fingerprint_sha256"],
    expected_receipt_fingerprint_sha256=failed_receipt["fingerprint_sha256"],
    expected_verification_fingerprint_sha256=failed_verification["fingerprint_sha256"],
)
assert failed_admission["status"] == "failure_evidence_ready_for_explicit_persistence_review"
assert failed_admission["candidate_memory"]["entries"][-1]["result"] == "failure"
blocked = build_plan(
    publication,
    load(base["artifact"]),
    verify(ROOT / base["artifact"], ROOT / "releases/v0.94.0-p5/SHA256SUMS.txt"),
    failed_admission["candidate_memory"],
)
assert blocked["status"] == "blocked"
assert blocked["reason"] == "latest_learning_evidence_failed:synthetic-p6-failure-test-only"
assert all(value is False for value in blocked["authority"].values())

print(json.dumps({
    "v0940p6_checksum": "pass",
    "v0940p6_implementation_binding": "pass",
    "v0940p6_p5_lineage": "pass",
    "v0940p6_record_verify_admit_replay": "pass",
    "v0940p6_planner_handoff": "pass",
    "v0940p6_failure_remains_blocked": "pass",
}, sort_keys=True))
