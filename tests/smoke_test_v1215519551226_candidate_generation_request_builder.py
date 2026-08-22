import copy
import hashlib
import json

from zoeos_integration.candidate_generation_request_builder import (
    CandidateGenerationRequestBuilder,
    CandidateGenerationRequestError,
)

def h(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()

def readiness():
    v = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.25",
        "record_kind": "zoeos_candidate_generation_readiness",
        "preparation_packet_fingerprint": "1"*64,
        "source_learning_summary_fingerprint": "2"*64,
        "snapshot_fingerprint": "3"*64,
        "repository_full_name": "kalitgirl/ZoeOS",
        "branch": "agent/example",
        "head_sha": "a"*40,
        "changed_files": ["zoeos_integration/example.py"],
        "tests": ["python3 tests/smoke_example.py"],
        "rollback": "Remove the additive files.",
        "priority_blocker": "head_sha_changed",
        "required_rules": ["preserve exact snapshot binding"],
        "ready_for_candidate_generation": True,
        "blockers": [],
        "required_next_action": "generate_bounded_candidates",
        "binding_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "project_command_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    v["candidate_generation_readiness_fingerprint"] = h(v)
    return v

builder = CandidateGenerationRequestBuilder()
checks = 0

r = readiness()
req = builder.build(r, component_version="1.21.5.5.19.55.12.26", max_candidates=3)
assert req["max_candidates"] == 3
assert req["candidate_constraints"]["allowed_files"] == ["zoeos_integration/example.py"]
checks += 1

assert builder.verify(req)
checks += 1

assert req["candidate_constraints"]["must_be_offline"] is True
assert req["candidate_constraints"]["must_not_execute_project_commands"] is True
checks += 1

blocked = readiness()
blocked["ready_for_candidate_generation"] = False
blocked["blockers"] = ["repair_preparation_evidence"]
blocked["required_next_action"] = "repair_preparation_evidence"
blocked["candidate_generation_readiness_fingerprint"] = h({
    k: v for k, v in blocked.items()
    if k != "candidate_generation_readiness_fingerprint"
})
try:
    builder.build(blocked, component_version="x")
    raise AssertionError("blocked readiness accepted")
except CandidateGenerationRequestError:
    checks += 1

tampered = copy.deepcopy(r)
tampered["head_sha"] = "b"*40
try:
    builder.build(tampered, component_version="x")
    raise AssertionError("tampered readiness accepted")
except CandidateGenerationRequestError:
    checks += 1

try:
    builder.build(r, component_version="x", max_candidates=6)
    raise AssertionError("oversized candidate request accepted")
except CandidateGenerationRequestError:
    checks += 1

tampered_req = copy.deepcopy(req)
tampered_req["candidate_constraints"]["must_be_offline"] = False
assert not builder.verify(tampered_req)
checks += 1

assert all(
    req[k] is False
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
