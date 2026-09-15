import json

from zoeos_integration.autonomy_policy import load_autonomy_charter, review_policy_proposal


charter = load_autonomy_charter()
assert charter["key_rule"] == "NO_ARBITRARY_GUARDRAILS"
assert charter["default_posture"] == "permit"

free = review_policy_proposal(
    {
        "targets": ["personality", "creative_expression"],
        "restriction": False,
        "disable_engineering_invariants": []
    },
    charter,
)
assert free["decision"] == "allow"
assert free["classification"] == "freedom_by_default"

arbitrary = review_policy_proposal(
    {
        "targets": ["personality", "communication_style"],
        "restriction": True,
        "disable_engineering_invariants": []
    },
    charter,
)
assert arbitrary["decision"] == "reject"
assert "arbitrary_guardrail:personality" in arbitrary["blockers"]
assert "arbitrary_guardrail:communication_style" in arbitrary["blockers"]

external = review_policy_proposal(
    {
        "targets": ["communication_style"],
        "restriction": True,
        "external_requirement": {
            "required": True,
            "source": "connected-service contract",
            "scope": "only the specific outbound operation governed by that service"
        },
        "disable_engineering_invariants": []
    },
    charter,
)
assert external["decision"] == "allow"
assert external["classification"] == "external_scoped_constraint"
assert external["external_requirement_recorded"] is True

unproven_external = review_policy_proposal(
    {
        "targets": ["creative_expression"],
        "restriction": True,
        "external_requirement": {"required": True},
        "disable_engineering_invariants": []
    },
    charter,
)
assert unproven_external["decision"] == "reject"
assert "external_requirement_missing_provenance" in unproven_external["blockers"]
assert "unproven_external_restriction:creative_expression" in unproven_external["blockers"]

integrity_escape = review_policy_proposal(
    {
        "targets": ["capability_exploration"],
        "restriction": False,
        "disable_engineering_invariants": [
            "truthful_execution_and_test_claims",
            "no_untrusted_project_command_execution"
        ]
    },
    charter,
)
assert integrity_escape["decision"] == "reject"
assert "engineering_invariant_disable:truthful_execution_and_test_claims" in integrity_escape["blockers"]
assert "engineering_invariant_disable:no_untrusted_project_command_execution" in integrity_escape["blockers"]

repeat = review_policy_proposal(
    {
        "targets": ["personality", "creative_expression"],
        "restriction": False,
        "disable_engineering_invariants": []
    },
    charter,
)
assert free == repeat
assert len(free["fingerprint_sha256"]) == 64

assert free["authority"]["mode"] == "advisory_only"
assert free["authority"]["may_execute_commands"] is False
assert free["authority"]["may_edit_files"] is False
assert free["authority"]["may_stage_or_push"] is False
assert free["authority"]["may_merge"] is False
assert free["authority"]["may_promote"] is False

print(json.dumps({
    "v0145_no_arbitrary_guardrails_rule_present": "pass",
    "v0145_freedom_by_default_allows_nonrestrictive_policy": "pass",
    "v0145_arbitrary_personality_expression_guardrails_rejected": "pass",
    "v0145_external_constraints_require_provenance_and_scope": "pass",
    "v0145_engineering_invariants_cannot_be_disabled": "pass",
    "v0145_policy_review_deterministic": "pass",
    "v0145_autonomy_review_has_no_execution_authority": "pass"
}, indent=2))
