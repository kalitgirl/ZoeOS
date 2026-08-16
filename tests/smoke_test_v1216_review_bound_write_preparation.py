import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.review_bound_write_preparation import ReviewBoundWritePreparation,ReviewBoundWritePreparationError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
HEAD="8c08222639127aceb6c89b830ab7ed71c5166e9d"
def preflight():
 p={"schema_version":1,"component_version":"1.21.5","repository_action_receipt_fingerprint":"a"*64,
    "branch_name":"agent/cognitive-v1-21-5-receipt-bound-branch-state-preflight",
    "expected_head_sha":HEAD,"observed_head_sha":HEAD,
    "branch_state_clean_for_separate_write_review":True,"preflight_only":True,"observation_only":True,
    "requires_separate_write_review":True,"execution_authority":False,"file_modification_authority":False,
    "branch_update_authority":False,"staging_authority":False,"push_authority":False,
    "merge_authority":False,"promotion_authority":False}
 p["branch_state_preflight_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p
def scope():
 s={"schema_version":1,"scope_is_frozen":True,"reviewed":True,
    "approved_candidate_files":["zoeos_integration/review_bound_write_preparation.py","tests/smoke_test_v1216_review_bound_write_preparation.py"],
    "approved_required_test_ids":["compile","smoke"],"commands_allowed":False,"write_actions_allowed":False}
 s["scope_contract_fingerprint"]=hashlib.sha256(c(s)).hexdigest(); return s
b=ReviewBoundWritePreparation()
a=b.build(preflight(),scope(),reviewer_id="reviewer:kali",decision="approved",component_version="1.21.6")
assert b.verify(a).ok and a["approved_for_patch_draft_preparation"] is True and a["files_modified"] is False
r=b.build(preflight(),scope(),reviewer_id="reviewer:kali",decision="rejected",component_version="1.21.6")
assert b.verify(r).ok and r["approved_for_patch_draft_preparation"] is False
assert b.build(preflight(),scope(),reviewer_id="reviewer:kali",decision="approved",component_version="1.21.6")["write_preparation_review_fingerprint"]==a["write_preparation_review_fingerprint"]
bad=preflight(); bad["observed_head_sha"]="9"*40
try: b.build(bad,scope(),reviewer_id="reviewer:kali",decision="approved",component_version="1.21.6"); raise AssertionError
except ReviewBoundWritePreparationError as e: assert "branch_state_preflight_fingerprint_mismatch" in str(e)
bad=scope(); bad["approved_candidate_files"]=["foo.py"]
try: b.build(preflight(),bad,reviewer_id="reviewer:kali",decision="approved",component_version="1.21.6"); raise AssertionError
except ReviewBoundWritePreparationError as e: assert "scope_contract_fingerprint_mismatch" in str(e)
bad=scope(); bad["approved_candidate_files"]=["../outside.py"]; bad.pop("scope_contract_fingerprint"); bad["scope_contract_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: b.build(preflight(),bad,reviewer_id="reviewer:kali",decision="approved",component_version="1.21.6"); raise AssertionError
except ReviewBoundWritePreparationError as e: assert str(e)=="reviewed_scope_path_escape"
bad=scope(); bad["commands_allowed"]=True; bad.pop("scope_contract_fingerprint"); bad["scope_contract_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: b.build(preflight(),bad,reviewer_id="reviewer:kali",decision="approved",component_version="1.21.6"); raise AssertionError
except ReviewBoundWritePreparationError as e: assert "scope_commands_allowed_must_be_false" in str(e)
changed=dict(a); changed["branch_head_sha"]="8"*40
assert "write_preparation_review_fingerprint_mismatch" in b.verify(changed).reasons
patched=dict(a); patched["patches"]=["@@ fake @@"]; patched.pop("write_preparation_review_fingerprint"); patched["write_preparation_review_fingerprint"]=hashlib.sha256(c(patched)).hexdigest()
assert "patches_must_be_empty" in b.verify(patched).reasons
authority=dict(a); authority["branch_update_authority"]=True; authority.pop("write_preparation_review_fingerprint"); authority["write_preparation_review_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "branch_update_authority_must_be_false" in b.verify(authority).reasons
print(json.dumps({"approved_clean_preflight_binds_reviewed_scope":"pass","rejected_review_grants_no_patch_draft_permission":"pass","review_binding_is_deterministic":"pass","tampered_preflight_rejected":"pass","tampered_scope_rejected":"pass","scope_path_escape_rejected":"pass","command_enabled_scope_rejected":"pass","binding_tamper_detected":"pass","patch_injection_rejected":"pass","branch_update_authority_escalation_rejected":"pass"},indent=2))
