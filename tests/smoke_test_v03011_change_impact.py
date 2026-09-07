import copy
import json
from pathlib import Path

from zoeos_integration.change_impact import (
    ChangeImpactError,
    evaluate_change_impact,
    load_change_impact_policy,
    validate_change_impact_policy,
)
from zoeos_integration.change_plan import ChangePlan, ChangePlanValidator

ROOT = Path(__file__).resolve().parents[1]
POLICY_PATH = ROOT / "CHANGE_IMPACT_POLICY.json"

policy_a = load_change_impact_policy(POLICY_PATH)
policy_b = load_change_impact_policy(POLICY_PATH)
assert policy_a == policy_b
assert tuple(int(part) for part in policy_a["version"].split(".")) >= (1, 0, 0)

insufficient = evaluate_change_impact(
    policy_a,
    ["zoeos_integration/release_validation_receipt.py"],
    ["tests/smoke_test_v03011_change_impact.py"],
)
assert insufficient["valid"] is False
assert insufficient["missing_required_tests"] == [
    "tests/smoke_test_v03010_release_validation_receipt.py"
]
assert {item["rule_id"] for item in insufficient["matched_rules"]} == {
    "integration_regression_guard",
    "release_validation_receipt_contract",
}

complete = evaluate_change_impact(
    policy_a,
    ["zoeos_integration/release_validation_receipt.py"],
    [
        "tests/smoke_test_v03010_release_validation_receipt.py",
        "tests/smoke_test_v03011_change_impact.py",
    ],
)
assert complete["valid"] is True
assert complete["missing_required_tests"] == []
assert complete["uncovered_files"] == []
assert len(complete["fingerprint_sha256"]) == 64
assert complete == evaluate_change_impact(
    policy_a,
    ["zoeos_integration/release_validation_receipt.py"],
    [
        "tests/smoke_test_v03011_change_impact.py",
        "tests/smoke_test_v03010_release_validation_receipt.py",
    ],
)

validator = ChangePlanValidator.from_project(ROOT)
missing_plan = ChangePlan(
    title="Receipt maintenance",
    touched_files=["zoeos_integration/release_validation_receipt.py"],
    required_tests=["tests/smoke_test_v03011_change_impact.py"],
    reason="Exercise project-aware impact coverage.",
    success_condition="Relevant regression tests are declared.",
)
missing_decision = validator.validate(missing_plan)
assert missing_decision.accepted is False
assert (
    "missing_impact_required_test:tests/smoke_test_v03010_release_validation_receipt.py"
    in missing_decision.errors
)

covered_plan = ChangePlan(
    title="Receipt maintenance",
    touched_files=["zoeos_integration/release_validation_receipt.py"],
    required_tests=[
        "tests/smoke_test_v03010_release_validation_receipt.py",
        "tests/smoke_test_v03011_change_impact.py",
    ],
    reason="Exercise project-aware impact coverage.",
    success_condition="Relevant regression tests are declared.",
)
covered_decision = validator.validate(covered_plan)
assert covered_decision.accepted is True, covered_decision.errors

legacy_plan = ChangePlan(
    title="Legacy fixture compatibility",
    touched_files=["zoeos_integration/change_plan.py"],
    required_tests=["tests/historical_fixture_name.py"],
    reason="Legacy policy-agnostic fixtures remain usable.",
    success_condition="Legacy constructor does not invent project-policy requirements.",
)
assert ChangePlanValidator().validate(legacy_plan).accepted is True

raw_policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
duplicate = copy.deepcopy(raw_policy)
duplicate["rules"].append(copy.deepcopy(duplicate["rules"][0]))
try:
    validate_change_impact_policy(duplicate)
    raise AssertionError("duplicate change-impact rule must fail")
except ChangeImpactError as exc:
    assert str(exc) == "duplicate_rule_id"

unsafe = copy.deepcopy(raw_policy)
unsafe["rules"][0]["required_tests"] = ["../outside.py"]
try:
    validate_change_impact_policy(unsafe)
    raise AssertionError("unsafe required-test path must fail")
except ChangeImpactError as exc:
    assert str(exc) == "path_traversal"

assert complete["authority"]["mode"] == "advisory_validation_only"
assert complete["authority"]["may_execute_commands"] is False
assert complete["authority"]["may_edit_files"] is False
assert complete["authority"]["may_stage_or_push"] is False
assert complete["authority"]["may_merge"] is False
assert complete["authority"]["may_promote"] is False

print(json.dumps({
    "v03011_change_impact_policy_deterministic": "pass",
    "v03011_unrelated_test_rejected_for_component_change": "pass",
    "v03011_relevant_component_tests_accept": "pass",
    "v03011_project_aware_change_plan_rejects_missing_impact_test": "pass",
    "v03011_project_aware_change_plan_accepts_complete_coverage": "pass",
    "v03011_legacy_change_plan_constructor_preserved": "pass",
    "v03011_duplicate_impact_rule_rejected": "pass",
    "v03011_unsafe_required_test_path_rejected": "pass",
    "v03011_change_impact_evidence_deterministic": "pass",
    "v03011_change_impact_has_no_execution_authority": "pass"
}, indent=2))
