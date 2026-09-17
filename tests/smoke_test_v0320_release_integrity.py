"""Bind the v0.32 package to validated implementation bytes and v0.31.1 lineage."""
import hashlib
import json
import re
from pathlib import Path
from release_baseline import historical_digest

from zoeos_integration.release_validation_receipt import verify_release_validation_receipt
from zoeos_integration.stable_baseline import resolve_verified_stable_baseline

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.32.0"
NAME = "ZoeOS_v0.32.0_stable_step.json"
EXPECTED_RELEASE_FILES = {
    NAME, "IMPLEMENTATION_VALIDATION_RECEIPT.json",
    "IMPLEMENTATION_VALIDATION_VERIFICATION.json", "CHANGELOG_VALIDATION_EXECUTION.txt",
}
EXPECTED_IMPLEMENTATION_FILES = {
    "CHANGE_IMPACT_POLICY.json", "NEXT_STEP_CAPABILITY_BACKLOG.json",
    "ROAD_TO_0_50.json", "SELF_INSPECTION_MANIFEST.json",
    "VALIDATION_EXECUTION_MANIFEST.json", "VALIDATION_EXECUTION_POLICY.json",
    "ZOEOS_SYSTEM_MANIFEST.json", "docs/VALIDATION_EXECUTION.md",
    "tests/smoke_test_v0320_validation_execution.py",
    "tests/smoke_test_validation_execution_fixture.py",
    "zoeos_integration/validation_execution.py",
}

artifact = json.loads((RELEASE / NAME).read_text())
assert artifact["schema"] == "zoeos.stable-step.v1"
assert artifact["version"] == "0.32.0"
assert artifact["stable_lineage_predecessor"] == "0.31.1"
assert artifact["stable_baseline"]["version"] == "0.31.1"
assert artifact["stable_baseline"]["artifact"] == "releases/v0.31.1/ZoeOS_v0.31.1_stable_step.json"
assert artifact["stable_baseline"]["artifact_sha256"] == "b621dd6015a734efc961bc874b00be89c58b7da6875cc9bbc90d5b0ce01a5713"
assert hashlib.sha256((ROOT / artifact["stable_baseline"]["artifact"]).read_bytes()).hexdigest() == artifact["stable_baseline"]["artifact_sha256"]

checksums = {}
for line in (RELEASE / "SHA256SUMS.txt").read_text().splitlines():
    digest, name = line.split("  ", 1)
    assert name in EXPECTED_RELEASE_FILES and name not in checksums
    assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert not (RELEASE / name).is_symlink()
    assert hashlib.sha256((RELEASE / name).read_bytes()).hexdigest() == digest
    checksums[name] = digest
assert set(checksums) == EXPECTED_RELEASE_FILES

receipt = json.loads((RELEASE / "IMPLEMENTATION_VALIDATION_RECEIPT.json").read_text())
verified = verify_release_validation_receipt(
    ROOT, receipt, expected_candidate_head_sha=artifact["implementation_head_sha"],
    expected_repository="kalitgirl/ZoeOS", expected_workflow_name="ZoeOS runtime validation",
)
assert verified["valid_for_stable_packaging"], verified
assert verified == json.loads((RELEASE / "IMPLEMENTATION_VALIDATION_VERIFICATION.json").read_text())
assert receipt["fingerprint_sha256"] == artifact["validation"]["receipt_fingerprint_sha256"]
assert receipt["workflow_run_id"] == artifact["validation"]["implementation_run_id"]
assert receipt["workflow_run_number"] == artifact["validation"]["implementation_run_number"]
assert artifact["validation"]["implementation_head_sha"] == artifact["implementation_head_sha"]
assert artifact["validation"]["implementation_result"] == "success"
assert artifact["validation"]["release_head_requires_revalidation"] is True
assert artifact["validation"]["focused_validation_cases"] >= 20

implementation_hashes = artifact["implementation_files_sha256"]
assert set(implementation_hashes) == EXPECTED_IMPLEMENTATION_FILES
assert all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in implementation_hashes.values())
manifest = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text())
current_version = tuple(map(int, manifest["version"].split(".")))
assert current_version >= (0, 32, 0)
if current_version == (0, 32, 0):
    # Check the packaged candidate against its implementation validation.
    # Future system releases retain historical evidence without freezing source forever.
    for path, digest in implementation_hashes.items():
        assert historical_digest(ROOT, 'v0.32.0', path) == digest, path
    for key in ("cognitive_transport", "internet", "uploads", "extensibility"):
        assert isinstance(manifest[key], dict), key
    assert manifest["cognitive_core"]["bounded_validation_execution_receipts"] is True

resolved = resolve_verified_stable_baseline(ROOT)
assert tuple(map(int, resolved["latest_stable_version"].split("."))) >= (0, 32, 0)
print(json.dumps({"v0320_checksums": "pass", "v0320_implementation_binding": "pass",
                  "v0320_v0311_lineage": "pass", "v0320_forward_compatibility": "pass"}))
