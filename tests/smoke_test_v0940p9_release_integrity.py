from __future__ import annotations

import hashlib
import json
from pathlib import Path
from release_baseline import historical_digest

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases" / "v0.94.0-p9"
NAME = "ZoeOS_v0.94.0-p9_stable_step.json"
P8 = ROOT / "releases" / "v0.94.0-p8" / "ZoeOS_v0.94.0-p8_stable_step.json"
P8_SHA = "d056e5bcda26877113ba597f5799b25af61a158554722f303ac93ee2e8e9510c"
START_COMMIT = "7c7c62eaf27878cffa767e6e9de004c72420e482"
START_TREE = "2116b8a4b76beef53ec099b88077f0c5bd201be6"


def digest(path: Path) -> str:
    assert path.is_file() and not path.is_symlink(), str(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


artifact_path = RELEASE / NAME
payload = json.loads(artifact_path.read_text(encoding="utf-8"))
assert payload["schema"] == "zoeos.stable-maintenance-step.v1"
assert payload["version"] == "0.94.0-p9"
assert payload["repository"] == "kalitgirl/ZoeOS"
assert payload["stable_base"] == {
    "version": "0.94.0-p8",
    "artifact": "releases/v0.94.0-p8/ZoeOS_v0.94.0-p8_stable_step.json",
    "artifact_sha256": P8_SHA,
    "immutable": True,
    "validated_candidate_commit": "75344828314fcfafaa645a064910abbc3f4ad85c",
    "validated_candidate_tree": "767e150db40387f9c37633c18c592bcb7a2f5bfa",
    "runtime_validation_run": 35199631059,
    "source_snapshot_run": 35199630999,
}
assert digest(P8) == P8_SHA
assert payload["starting_repository"] == {
    "commit": START_COMMIT,
    "tree": START_TREE,
    "latest_verified_pr_head": "9361b707e754c5e73d7b345f5cebf35c3bb9441e",
    "runtime_validation_run": 35223860548,
    "source_snapshot_run": 35223860552,
    "source_snapshot_tree_verified": True,
}
assert (RELEASE / "SHA256SUMS.txt").read_text(encoding="utf-8") == f"{digest(artifact_path)}  {NAME}\n"
for relative, expected in payload["implementation_files_sha256"].items():
    rel = Path(relative)
    assert not rel.is_absolute() and ".." not in rel.parts
    assert historical_digest(ROOT, "v0.94.0-p9", relative) == expected, relative
assert payload["authority_added"] is False
assert payload["validation"]["remote_ci"] == "required_on_exact_repaired_candidate_before_promotion"
manifest = json.loads((ROOT / "zoeos_integration/SAFE_STEP_PREPARATION_MANIFEST_V0940P9.json").read_text(encoding="utf-8"))
assert manifest["stable_base"]["sha256"] == P8_SHA
assert manifest["removed_test_validation_test"] == "tests/smoke_test_v0940p9_removed_test_validation.py"
assert manifest["validation_routing_regression_test"] == "tests/smoke_test_v0940p9_validation_routing_regressions.py"
policy = json.loads((ROOT / "zoeos_integration/SAFE_STEP_PREPARATION_POLICY_V0940P9.json").read_text(encoding="utf-8"))
assert policy["requirements"]["recompute_delta_internally"] is True
assert policy["requirements"]["require_independently_retained_anchor_fingerprints"] is True
assert policy["requirements"]["protect_stable_checksum_path_anywhere"] is True
assert policy["requirements"]["require_focused_validation_for_added_or_modified_tests"] is True
assert policy["requirements"]["recognize_nested_test_directories"] is True
assert policy["requirements"]["distinguish_runnable_tests_from_test_support_files"] is True
assert policy["requirements"]["require_owning_suite_validation_for_test_support_files"] is True
assert policy["requirements"]["release_evidence_precedes_nested_test_classification"] is True
assert policy["requirements"]["distinguish_removed_runnable_tests_from_removed_support_files"] is True
assert policy["requirements"]["recognize_repository_declared_python_test_naming_forms"] is True
assert policy["requirements"]["require_owning_compile_or_test_validation_for_other_source"] is True
assert policy["requirements"]["require_coverage_review_for_removed_tests"] is True
assert policy["requirements"]["bind_receipt_template_to_packet_fingerprint"] is True
assert policy["requirements"]["require_validation_receipt_before_success_learning"] is True
assert all(value is False for value in policy["authority"].values())
rules = json.loads((ROOT / "zoeos_integration/SAFE_STEP_PREPARATION_LEARNING_RULES_V0940P9.json").read_text(encoding="utf-8"))
assert len(rules["rules"]) >= 10 and rules["persistence_authority"] is False
assert any(rule["id"] == "test-delta-kind-determines-validation" for rule in rules["rules"])
assert any(rule["id"] == "nested-tests-and-support-files-need-distinct-validation" for rule in rules["rules"])
assert any(rule["id"] == "release-evidence-precedes-test-heuristics" for rule in rules["rules"])
assert any(rule["id"] == "removed-test-support-still-needs-owning-suite" for rule in rules["rules"])
assert any(rule["id"] == "repository-test-runners-outrank-narrow-name-heuristics" for rule in rules["rules"])
assert any(rule["id"] == "other-source-never-gets-silent-validation-gap" for rule in rules["rules"])
source = (ROOT / "zoeos_integration/safe_step_preparation.py").read_text(encoding="utf-8")
assert "prepare_safe_step" in source
assert "pending_validation" in source
assert "expected_previous_fingerprint" in source
assert "recompute_preparation_fingerprint" in source
print(json.dumps({
    "v0940p9_artifact_checksum": "pass",
    "v0940p9_p8_lineage": "pass",
    "v0940p9_starting_repository_binding": "pass",
    "v0940p9_implementation_binding": "pass",
    "v0940p9_policy_manifest_learning_rules": "pass",
    "v0940p9_no_added_authority": "pass",
}, sort_keys=True))
