import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.verified_required_test_evidence_gate import (
    VerifiedRequiredTestEvidenceGate,
    VerifiedRequiredTestEvidenceGateError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def auth():
    a={
        "schema_version":1,
        "component_version":"1.21.5.5.19.55.12",
        "record_kind":"zoeos_verified_commit_preparation_authorization",
        "source_verified_staging_fingerprint":"a"*64,
        "candidate_id":"small",
        "exact_staged_file_count":2,
        "exact_staged_paths":["tests/test_x.py","zoeos_integration/x.py"],
        "exact_staged_hashes":{"tests/test_x.py":"b"*64,"zoeos_integration/x.py":"c"*64},
        "staged_path_set_reverified":True,
        "staged_blob_hashes_reverified":True,
        "unstaged_tracked_tree_clean_verified":True,
        "no_unexpected_untracked_files_verified":True,
        "required_tests":["smoke","integrity"],
        "rollback_plan":"git reset --soft HEAD^",
        "commit_scope":"local_only",
        "local_commit_authorized_next":True,
        "authorization_only":True,
        "network_action_performed":False,
        "repository_action_performed":False,
        "project_command_executed":False,
        "commit_created":False,
        "push_performed":False,
    }
    a["commit_preparation_fingerprint"]=hashlib.sha256(c(a)).hexdigest()
    return a

def evidence():
    return [
        {"test_name":"smoke","status":"completed","conclusion":"success","evidence_sha256":"1"*64,"evidence_label":"local smoke"},
        {"test_name":"integrity","status":"completed","conclusion":"success","evidence_sha256":"2"*64,"evidence_label":"integrity check"},
    ]

g=VerifiedRequiredTestEvidenceGate()
d=g.verify(auth(),evidence(),component_version="1.21.5.5.19.55.12.1")
assert g.verify_decision(d).ok
assert d["local_commit_execution_permitted_next"] is True
assert d["required_test_count"]==2
assert d["commit_created"] is False

d2=g.verify(auth(),list(reversed(evidence())),component_version="1.21.5.5.19.55.12.1")
assert d2["required_test_evidence_fingerprint"]==d["required_test_evidence_fingerprint"]

for mutate,needle in [
    ("missing","test_evidence_set_mismatch"),
    ("failure","test_not_successful"),
    ("incomplete","test_not_completed"),
    ("hash","evidence_sha256_required"),
]:
    rows=evidence()
    if mutate=="missing": rows=rows[:1]
    elif mutate=="failure": rows[0]["conclusion"]="failure"
    elif mutate=="incomplete": rows[0]["status"]="in_progress"
    elif mutate=="hash": rows[0]["evidence_sha256"]=""
    try:
        g.verify(auth(),rows,component_version="1.21.5.5.19.55.12.1")
        raise AssertionError
    except VerifiedRequiredTestEvidenceGateError as exc:
        assert needle in str(exc)

bad=auth()
bad["candidate_id"]="tampered"
try:
    g.verify(bad,evidence(),component_version="1.21.5.5.19.55.12.1")
    raise AssertionError
except VerifiedRequiredTestEvidenceGateError as exc:
    assert "commit_preparation_fingerprint_mismatch" in str(exc)

changed=dict(d)
changed["local_commit_execution_permitted_next"]=False
assert "required_test_evidence_fingerprint_mismatch" in g.verify_decision(changed).reasons

false=dict(d)
false["commit_created"]=True
false.pop("required_test_evidence_fingerprint")
false["required_test_evidence_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "commit_created_must_be_false" in g.verify_decision(false).reasons

print(json.dumps({
    "all_required_tests_verified":"pass",
    "deterministic_test_evidence_decision":"pass",
    "missing_test_evidence_rejected":"pass",
    "failed_test_rejected":"pass",
    "incomplete_test_rejected":"pass",
    "missing_evidence_hash_rejected":"pass",
    "commit_authorization_tamper_rejected":"pass",
    "decision_tamper_detected":"pass",
    "false_commit_claim_rejected":"pass"
},indent=2))
