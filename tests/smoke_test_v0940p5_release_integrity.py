"""Verify the immutable p5 package and its recorder/verifier/planner handoff."""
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
from zoeos_integration.safe_step_planner import build_plan, inspect_and_plan
from zoeos_integration.stable_publication_contract import verify_publication_contract


def load(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


RELEASE = "releases/v0.94.0-p5/"
ARTIFACT = RELEASE + "ZoeOS_v0.94.0-p5_stable_step.json"
payload = load(ARTIFACT)
assert payload["schema"] == "zoeos.stable-maintenance-step.v1"
assert payload["version"] == "0.94.0-p5"
assert verify(ROOT / ARTIFACT, ROOT / (RELEASE + "SHA256SUMS.txt"))["verified"] is True
base = payload["stable_base"]
assert base["version"] == "0.94.0-p4" and base["immutable"] is True
assert base["artifact_sha256"] == "d89ed9a21c7e78d607cf471d0e711602148e8f59137ada057d958f9609d560d1"
assert hashlib.sha256((ROOT / base["artifact"]).read_bytes()).hexdigest() == base["artifact_sha256"]
for relative, digest in payload["implementation_files_sha256"].items():
    path = ROOT / relative
    assert path.is_file() and not path.is_symlink(), relative
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, relative

manifest = load("zoeos_integration/SAFE_STEP_EVIDENCE_RECEIPT_VERIFIER_MANIFEST.json")
assert manifest["version"] == "0.94.0-p5" and manifest["authority_added"] is False
assert manifest["policy"]["max_input_bytes"] == 2 * 1024 * 1024
for relative, digest in manifest["dependency_files_sha256"].items():
    assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == digest, relative
memory = load(manifest["input_memory"])
receipt = load(manifest["recorded_receipt"])
verified = verify_candidate_update(memory, manifest["recorded_evidence"], receipt, **manifest["retained_anchors"])
assert verified["status"] == "verified_candidate_transition"
assert all(v is False for v in verified["authority"].values())
candidate = load(manifest["candidate_memory"])
assert candidate == receipt["candidate_memory"]
assert candidate["entries"][:-1] == memory["entries"]
assert candidate["entries"][-1]["sequence"] == 7
assert candidate["entries"][-1]["evidence_id"] == "runtime-validation-709-source-snapshot-57"
publication = verify_publication_contract(ROOT, manifest["publication_contract"])
assert publication["maintenance_chain"][-1]["version"] == "0.94.0-p4"
plan = inspect_and_plan(ROOT, manifest["publication_contract"], base["artifact"],
                        "releases/v0.94.0-p4/SHA256SUMS.txt", manifest["candidate_memory"])
assert plan["status"] == "ready_for_review_only_preparation"
assert plan["candidate"]["base_maintenance_version"] == "0.94.0-p4"
assert plan["candidate"]["version"] == "0.95.0"
assert plan["memory_summary"] == {"entry_count": 7, "success_count": 5, "failure_count": 2, "latest_sequence": 7}

# Synthetic failed outcome is verified as intact, not promoted to success.
failure = {"result": "failure", "evidence_id": "synthetic-failure-test-only",
           "finding": "Regression fixture, not a real build outcome.", "learning_rules": []}
failed_receipt = build_candidate_update(candidate, failure)
failed_verification = verify_candidate_update(
    candidate, failure, failed_receipt,
    expected_memory_fingerprint_sha256=failed_receipt["input_memory_fingerprint_sha256"],
    expected_receipt_fingerprint_sha256=failed_receipt["fingerprint_sha256"],
)
assert failed_verification["appended_evidence"]["result"] == "failure"
blocked = build_plan(publication, load(base["artifact"]),
                     verify(ROOT / base["artifact"], ROOT / "releases/v0.94.0-p4/SHA256SUMS.txt"),
                     failed_receipt["candidate_memory"])
assert blocked["status"] == "blocked"
assert blocked["reason"] == "latest_learning_evidence_failed:synthetic-failure-test-only"
assert all(v is False for v in blocked["authority"].values())
print(json.dumps({"v0940p5_checksum": "pass", "v0940p5_implementation_binding": "pass",
                  "v0940p5_p4_lineage": "pass", "v0940p5_receipt_replay": "pass",
                  "v0940p5_planner_handoff": "pass", "v0940p5_failure_remains_blocked": "pass"}, sort_keys=True))
