import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.validated_in_memory_state_update import ValidatedInMemoryStateUpdate,ValidatedInMemoryStateUpdateError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
PARENT="bdca3b89b8a5de27c67089fb7c37a944ff064acc"; CANDIDATE="9"*40

def handler(kind,passed=True):
    checks={"identity":passed}
    r={"schema_version":1,"component_version":"1.21.5.5.7","source":"route_specific_handler_preparation",
       "handler_preparation_fingerprint":"a"*64,"candidate_sha":CANDIDATE,"candidate_branch":"agent/future",
       "verified_parent_sha":PARENT,"handler_kind":kind,"check_results":checks,"validation_passed":passed,
       "failed_checks":[] if passed else ["identity"],"validation_reasons":[],"evidence_only":True,
       "mutation_performed":False,"repository_action_performed":False,"lineage_mutation_performed":False,
       "learning_mutation_performed":False,"commands":[],"write_actions":[],"dedupe_key":"b"*64,
       "execution_authority":False,"file_modification_authority":False,"branch_creation_authority":False,
       "staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
    r["handler_validation_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r

b=ValidatedInMemoryStateUpdate(capacity=6)
state=b.new_state()
stable,receipt=b.apply(state,handler("stable_lineage_admission_precheck"),component_version="1.21.5.5.8")
assert b.verify_receipt(receipt).ok and len(stable["stable_lineage"])==1 and receipt["file_mutation_performed"] is False
failed_state,failed_receipt=b.apply(b.new_state(),handler("failed_candidate_quarantine_precheck"),component_version="1.21.5.5.8")
assert len(failed_state["failed_learning"])==1 and failed_receipt["target_bucket"]=="failed_learning"
held_state,held_receipt=b.apply(b.new_state(),handler("candidate_validation_recheck_preparation"),component_version="1.21.5.5.8")
assert len(held_state["held_candidates"])==1 and held_receipt["target_bucket"]=="held_candidates"
stable2,replay=b.apply(stable,handler("stable_lineage_admission_precheck"),component_version="1.21.5.5.8")
assert len(stable2["stable_lineage"])==1 and replay["duplicate_replay"] is True and replay["in_memory_mutation_performed"] is False

try:
    b.apply(b.new_state(),handler("stable_lineage_admission_precheck",False),component_version="1.21.5.5.8"); raise AssertionError
except ValidatedInMemoryStateUpdateError as e:
    assert "passing_handler_validation_required" in str(e)

bad=handler("stable_lineage_admission_precheck"); bad["candidate_sha"]="8"*40
try:
    b.apply(b.new_state(),bad,component_version="1.21.5.5.8"); raise AssertionError
except ValidatedInMemoryStateUpdateError as e:
    assert "handler_validation_fingerprint_mismatch" in str(e)

bad_state=b.new_state(); bad_state["stable_lineage"].append({"candidate_sha":"7"*40})
try:
    b.apply(bad_state,handler("stable_lineage_admission_precheck"),component_version="1.21.5.5.8"); raise AssertionError
except ValidatedInMemoryStateUpdateError as e:
    assert "state_fingerprint_mismatch" in str(e)

conflict=b.new_state(); conflict["failed_learning"].append({"candidate_sha":CANDIDATE})
m=dict(conflict); m.pop("state_fingerprint"); conflict["state_fingerprint"]=hashlib.sha256(c(m)).hexdigest()
try:
    b.apply(conflict,handler("stable_lineage_admission_precheck"),component_version="1.21.5.5.8"); raise AssertionError
except ValidatedInMemoryStateUpdateError as e:
    assert "candidate_state_conflict" in str(e)

changed=dict(receipt); changed["file_mutation_performed"]=True
assert "state_update_receipt_fingerprint_mismatch" in b.verify_receipt(changed).reasons

false_write=dict(receipt); false_write["file_mutation_performed"]=True
false_write.pop("state_update_receipt_fingerprint"); false_write["state_update_receipt_fingerprint"]=hashlib.sha256(c(false_write)).hexdigest()
assert "file_mutation_performed_must_be_false" in b.verify_receipt(false_write).reasons

authority=dict(receipt); authority["promotion_authority"]=True
authority.pop("state_update_receipt_fingerprint"); authority["state_update_receipt_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "promotion_authority_must_be_false" in b.verify_receipt(authority).reasons

print(json.dumps({
 "passing_admission_handler_updates_in_memory_lineage":"pass",
 "passing_quarantine_handler_updates_learning_memory":"pass",
 "passing_hold_handler_updates_held_memory":"pass",
 "exact_replay_is_idempotent":"pass",
 "failed_handler_cannot_mutate":"pass",
 "tampered_handler_rejected":"pass",
 "tampered_state_rejected":"pass",
 "cross_bucket_conflict_rejected":"pass",
 "false_file_mutation_claim_rejected":"pass",
 "authority_escalation_rejected":"pass"
},indent=2))
