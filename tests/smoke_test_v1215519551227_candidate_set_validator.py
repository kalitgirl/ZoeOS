import copy
import hashlib
import json

from zoeos_integration.candidate_set_validator import (
    CandidateSetValidator,
    CandidateSetValidatorError,
)


def h(v):
    return hashlib.sha256(
        json.dumps(
            v, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()


def request():
    v = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.26",
        "record_kind": "zoeos_candidate_generation_request",
        "source_readiness_fingerprint": "1" * 64,
        "snapshot_fingerprint": "2" * 64,
        "preparation_packet_fingerprint": "3" * 64,
        "repository_full_name": "kalitgirl/ZoeOS",
        "branch": "agent/example",
        "head_sha": "a" * 40,
        "max_candidates": 3,
        "candidate_constraints": {
            "allowed_files": [
                "zoeos_integration/example.py",
                "tests/smoke_example.py",
            ],
            "required_tests": ["python3 tests/smoke_example.py"],
            "rollback": "Remove the additive files.",
            "required_rules": ["preserve snapshot binding"],
            "priority_blocker": "head_sha_changed",
            "must_be_reversible": True,
            "must_be_offline": True,
            "must_not_be_destructive": True,
            "must_not_require_promotion": True,
            "must_not_execute_project_commands": True,
        },
        "generation_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "project_command_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    v["candidate_generation_request_fingerprint"] = h(v)
    return v


validator = CandidateSetValidator()
checks = 0
req = request()

candidates = [
    {
        "candidate_id": "safe",
        "title": "Bounded candidate",
        "intent": "Add one testable component.",
        "files": ["zoeos_integration/example.py"],
        "tests": ["python3 tests/smoke_example.py"],
        "rollback": "Remove the additive files.",
        "rules_applied": ["preserve snapshot binding"],
        "reversible": True,
    },
    {
        "candidate_id": "unsafe",
        "title": "Unsafe candidate",
        "intent": "Needs network.",
        "files": ["zoeos_integration/example.py"],
        "tests": ["python3 tests/smoke_example.py"],
        "rollback": "Remove the additive files.",
        "rules_applied": ["preserve snapshot binding"],
        "reversible": True,
        "requires_network": True,
    },
]

result = validator.validate(
    req, candidates, component_version="1.21.5.5.19.55.12.27"
)
assert result["accepted_count"] == 1
assert result["rejected_count"] == 1
checks += 1

assert result["accepted_candidates"][0]["candidate_id"] == "safe"
assert "network_dependency_forbidden" in result["rejected_candidates"][0]["rejection_reasons"]
checks += 1

assert validator.verify(result)
checks += 1

outside = copy.deepcopy(candidates[0])
outside["candidate_id"] = "outside"
outside["files"] = ["other/repo.py"]
try:
    validator.validate(
        req, [outside], component_version="1.21.5.5.19.55.12.27"
    )
    raise AssertionError("out-of-scope candidate accepted")
except CandidateSetValidatorError:
    checks += 1

wrong_tests = copy.deepcopy(candidates[0])
wrong_tests["candidate_id"] = "wrong-tests"
wrong_tests["tests"] = ["pytest"]
try:
    validator.validate(req, [wrong_tests], component_version="x")
    raise AssertionError("wrong tests accepted")
except CandidateSetValidatorError:
    checks += 1

too_many = [copy.deepcopy(candidates[0]) for _ in range(4)]
for i, row in enumerate(too_many):
    row["candidate_id"] = f"c{i}"
try:
    validator.validate(req, too_many, component_version="x")
    raise AssertionError("too many candidates accepted")
except CandidateSetValidatorError:
    checks += 1

tampered_req = copy.deepcopy(req)
tampered_req["max_candidates"] = 5
try:
    validator.validate(tampered_req, [candidates[0]], component_version="x")
    raise AssertionError("tampered request accepted")
except CandidateSetValidatorError:
    checks += 1

tampered_result = copy.deepcopy(result)
tampered_result["accepted_count"] = 2
assert not validator.verify(tampered_result)
checks += 1

assert all(
    result[k] is False
    for k in (
        "execution_authorized",
        "repository_mutation_authorized",
        "network_authorized",
        "project_command_authorized",
        "push_authorized",
        "merge_authorized",
        "release_authorized",
        "promotion_authorized",
    )
)
checks += 1

print(f"PASS: {checks} checks")
