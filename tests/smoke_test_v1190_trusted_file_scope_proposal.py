import hashlib,json,sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.trusted_file_scope_proposal import (
    TrustedFileScopeProposal as Builder,
    TrustedFileScopeProposalError as Error,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def binding(decision="approved"):
    b={
        "schema_version":1,
        "component_version":"1.18.0",
        "source":"trusted_fix_hypothesis_detail",
        "hypothesis_detail_fingerprint":"a"*64,
        "review_binding_fingerprint":"b"*64,
        "planner_fingerprint":"c"*64,
        "summary_fingerprint":"d"*64,
        "proposal_fingerprint":"e"*64,
        "trusted_hypothesis_catalog_fingerprint":"f"*64,
        "proposal_id":"fix-hypothesis-123",
        "finding_id":"smoke-regression-contract",
        "hypothesis_id":"hypothesis:smoke-contract-drift",
        "reviewer_id":"reviewer:kali",
        "decision":decision,
        "review_note":"",
        "approved_for_file_scope_proposal_preparation":decision=="approved",
        "file_scope_proposal_preparation_only":True,
        "review_required_before_any_file_scope_is_accepted":True,
        "review_required_before_any_code_change":True,
        "advisory_only":True,
        "commands":[],
        "touched_files":[],
        "patches":[],
        "write_actions":[],
        "execution_authority":False,
        "staging_authority":False,
        "push_authority":False,
        "merge_authority":False,
        "promotion_authority":False,
        "claims_modified_code":False,
        "claims_executed":False,
        "claims_staged":False,
        "claims_pushed":False,
        "claims_merged":False,
        "claims_promoted":False,
    }
    b["detail_review_fingerprint"]=hashlib.sha256(c(b)).hexdigest()
    return b

def catalog():
    x={
        "schema_version":1,
        "component_version":"1.19.0",
        "commands_allowed":False,
        "patches_allowed":False,
        "write_actions_allowed":False,
        "arbitrary_paths_allowed":False,
        "entries":{
            "hypothesis:smoke-contract-drift":{
                "scope_id":"scope:smoke-contract-review",
                "candidate_files":[
                    ".github/workflows/zoeos-runtime-validation.yml",
                    "tests/test_smoke_regression.py",
                ],
                "required_test_ids":[
                    "compile",
                    "smoke",
                ],
                "scope_rationale":
                    "These are the predeclared workflow and regression-test files associated with the reviewed hypothesis.",
                "commands":[],
                "patches":[],
                "write_actions":[],
            }
        },
    }
    x["catalog_fingerprint"]=hashlib.sha256(c(x)).hexdigest()
    return x

b=Builder()
proposal=b.build(binding(),catalog(),component_version="1.19.0")
assert b.verify(proposal).ok
assert proposal["proposal_only"] is True
assert proposal["required_review"] is True
assert proposal["advisory_only"] is True
assert proposal["executable"] is False
assert proposal["candidate_files"]==[
    ".github/workflows/zoeos-runtime-validation.yml",
    "tests/test_smoke_regression.py",
]
assert proposal["required_test_ids"]==["compile","smoke"]
assert proposal["commands"]==[]
assert proposal["patches"]==[]
assert proposal["write_actions"]==[]
assert proposal["claims_files_modified"] is False

same=b.build(binding(),catalog(),component_version="1.19.0")
assert same["file_scope_proposal_fingerprint"]==proposal["file_scope_proposal_fingerprint"]

try:
    b.build(binding("rejected"),catalog(),component_version="1.19.0")
    raise AssertionError("rejected review accepted")
except Error as exc:
    assert "detail_review_decision_must_be_approved" in str(exc)

bad=binding()
bad["hypothesis_id"]="unknown"
bad.pop("detail_review_fingerprint")
bad["detail_review_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(bad,catalog(),component_version="1.19.0")
    raise AssertionError("unmapped hypothesis accepted")
except Error as exc:
    assert "trusted_scope_mapping_required" in str(exc)

bad=catalog()
bad["commands_allowed"]=True
try:
    b.build(binding(),bad,component_version="1.19.0")
    raise AssertionError("tampered catalog accepted")
except Error as exc:
    assert "catalog_fingerprint_mismatch" in str(exc)

bad=catalog()
bad["commands_allowed"]=True
bad.pop("catalog_fingerprint")
bad["catalog_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(binding(),bad,component_version="1.19.0")
    raise AssertionError("command-enabled catalog accepted")
except Error as exc:
    assert "catalog_commands_allowed_must_be_false" in str(exc)

bad=catalog()
bad["entries"]["hypothesis:smoke-contract-drift"]["candidate_files"]=["../outside.py"]
bad.pop("catalog_fingerprint")
bad["catalog_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(binding(),bad,component_version="1.19.0")
    raise AssertionError("path escape accepted")
except Error as exc:
    assert str(exc)=="scope_path_escape"

bad=catalog()
bad["entries"]["hypothesis:smoke-contract-drift"]["commands"]=["pytest -q"]
bad.pop("catalog_fingerprint")
bad["catalog_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(binding(),bad,component_version="1.19.0")
    raise AssertionError("commanded scope accepted")
except Error as exc:
    assert "scope_commands_must_be_empty" in str(exc)

changed=dict(proposal)
changed["candidate_files"]=["foo.py"]
assert "file_scope_proposal_fingerprint_mismatch" in b.verify(changed).reasons

exec_p=dict(proposal)
exec_p["executable"]=True
exec_p.pop("file_scope_proposal_fingerprint")
exec_p["file_scope_proposal_fingerprint"]=hashlib.sha256(c(exec_p)).hexdigest()
assert "executable_must_be_false" in b.verify(exec_p).reasons

write_p=dict(proposal)
write_p["claims_files_modified"]=True
write_p.pop("file_scope_proposal_fingerprint")
write_p["file_scope_proposal_fingerprint"]=hashlib.sha256(c(write_p)).hexdigest()
assert "claims_files_modified_must_be_false" in b.verify(write_p).reasons

authority=dict(proposal)
authority["merge_authority"]=True
authority.pop("file_scope_proposal_fingerprint")
authority["file_scope_proposal_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "merge_authority_must_be_false" in b.verify(authority).reasons

print(json.dumps({
    "approved_detail_review_creates_file_scope_proposal":"pass",
    "proposal_is_deterministic":"pass",
    "rejected_detail_review_rejected":"pass",
    "unmapped_hypothesis_cannot_invent_scope":"pass",
    "tampered_catalog_rejected":"pass",
    "command_enabled_catalog_rejected":"pass",
    "path_escape_rejected":"pass",
    "commanded_scope_entry_rejected":"pass",
    "proposal_tamper_detected":"pass",
    "executable_write_and_authority_escalation_rejected":"pass"
},indent=2))
