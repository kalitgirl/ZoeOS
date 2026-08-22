import copy
import hashlib
import json

from zoeos_integration.safe_candidate_selector import (
    SafeCandidateSelector,
    SafeCandidateSelectorError,
)


def h(v):
    return hashlib.sha256(
        json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def candidate(cid, files, tests, rules, accepted=True, reasons=None):
    v = {
        "candidate_id": cid,
        "title": f"title-{cid}",
        "intent": f"intent-{cid}",
        "files": files,
        "tests": tests,
        "rollback": "Remove additive files.",
        "rules_applied": rules,
        "reversible": True,
        "accepted": accepted,
        "rejection_reasons": list(reasons or []),
    }
    v["candidate_fingerprint"] = h(v)
    return v


def candidate_set():
    accepted = [
        candidate(
            "larger",
            ["a.py", "b.py"],
            ["python3 t1.py", "python3 t2.py"],
            ["r1"],
        ),
        candidate(
            "small",
            ["a.py"],
            ["python3 t1.py"],
            ["r1", "r2"],
        ),
    ]
    rejected = [
        candidate(
            "bad",
            ["a.py"],
            ["python3 t1.py"],
            ["r1"],
            accepted=False,
            reasons=["network_dependency_forbidden"],
        )
    ]
    v = {
        "schema_version": 1,
        "component_version": "1.21.5.5.19.55.12.27",
        "record_kind": "zoeos_validated_candidate_set",
        "source_request_fingerprint": "1"*64,
        "snapshot_fingerprint": "2"*64,
        "accepted_candidates": accepted,
        "rejected_candidates": rejected,
        "accepted_count": 2,
        "rejected_count": 1,
        "selection_ready": True,
        "validation_only": True,
        "execution_authorized": False,
        "repository_mutation_authorized": False,
        "network_authorized": False,
        "project_command_authorized": False,
        "push_authorized": False,
        "merge_authorized": False,
        "release_authorized": False,
        "promotion_authorized": False,
    }
    v["validated_candidate_set_fingerprint"] = h(v)
    return v


selector = SafeCandidateSelector()
checks = 0
cs = candidate_set()

decision = selector.select(
    cs, component_version="1.21.5.5.19.55.12.28"
)
assert decision["selected_candidate_id"] == "small"
checks += 1

assert selector.verify(decision)
checks += 1

assert decision["selection_score"]["file_count"] == 1
assert decision["selection_score"]["test_count"] == 1
checks += 1

tampered_set = copy.deepcopy(cs)
tampered_set["accepted_count"] = 99
try:
    selector.select(tampered_set, component_version="x")
    raise AssertionError("tampered candidate set accepted")
except SafeCandidateSelectorError:
    checks += 1

bad_candidate = copy.deepcopy(cs)
bad_candidate["accepted_candidates"][0]["reversible"] = False
bad_candidate["accepted_candidates"][0]["candidate_fingerprint"] = h({
    k: v for k, v in bad_candidate["accepted_candidates"][0].items()
    if k != "candidate_fingerprint"
})
bad_candidate["validated_candidate_set_fingerprint"] = h({
    k: v for k, v in bad_candidate.items()
    if k != "validated_candidate_set_fingerprint"
})
try:
    selector.select(bad_candidate, component_version="x")
    raise AssertionError("non-reversible accepted candidate allowed")
except SafeCandidateSelectorError:
    checks += 1

tampered_decision = copy.deepcopy(decision)
tampered_decision["selected_candidate_id"] = "changed"
assert not selector.verify(tampered_decision)
checks += 1

assert all(
    decision[k] is False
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
