import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.route_specific_handler_preparation import RouteSpecificHandlerPreparation,RouteSpecificHandlerPreparationError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
PARENT="b2e5759b4e6b8d79a5680f5d1ac811fba7998f5b"
def work(kind):
    intake={"prepare_stable_lineage_admission":"verified_candidate_admission_intake",
            "prepare_failed_candidate_quarantine":"failed_candidate_learning_intake",
            "recheck_exact_candidate_validation":"candidate_hold_intake"}[kind]
    status="completed" if kind!="recheck_exact_candidate_validation" else "in_progress"
    conclusion="success" if kind=="prepare_stable_lineage_admission" else ("failure" if kind=="prepare_failed_candidate_quarantine" else "")
    w={"schema_version":1,"component_version":"1.21.5.5.5","source":"outcome_intake_bridge",
       "outcome_intake_fingerprint":"a"*64,"candidate_sha":"9"*40,"candidate_version":"future",
       "candidate_branch":"agent/future","verified_parent_sha":PARENT,"validation_status":status,
       "validation_conclusion":conclusion,"validation_run":188 if status=="completed" else 0,
       "validation_number":189 if status=="completed" else 0,
       "failed_step":"Run ZoeOS regression smoke tests" if kind=="prepare_failed_candidate_quarantine" else "",
       "intake_kind":intake,"work_item_kind":kind,"priority":"normal","consumes_validation_evidence":True,
       "work_item_state":"prepared","commands":[],"write_actions":[],"mutation_performed":False,
       "repository_action_performed":False,"lineage_mutation_performed":False,"work_item_is_advisory_only":True,
       "dedupe_key":"b"*64,"execution_authority":False,"file_modification_authority":False,
       "branch_creation_authority":False,"staging_authority":False,"push_authority":False,
       "merge_authority":False,"promotion_authority":False}
    w["work_queue_fingerprint"]=hashlib.sha256(c(w)).hexdigest(); return w

b=RouteSpecificHandlerPreparation()
a=b.build(work("prepare_stable_lineage_admission"),component_version="1.21.5.5.6")
assert b.verify(a).ok and a["handler_kind"]=="stable_lineage_admission_precheck" and a["handler_can_mutate"] is False
q=b.build(work("prepare_failed_candidate_quarantine"),component_version="1.21.5.5.6")
assert b.verify(q).ok and q["handler_kind"]=="failed_candidate_quarantine_precheck"
h=b.build(work("recheck_exact_candidate_validation"),component_version="1.21.5.5.6")
assert b.verify(h).ok and h["handler_kind"]=="candidate_validation_recheck_preparation"
a2=b.build(work("prepare_stable_lineage_admission"),component_version="1.21.5.5.6")
assert a2["handler_preparation_fingerprint"]==a["handler_preparation_fingerprint"]
bad=work("prepare_stable_lineage_admission"); bad["work_item_kind"]="prepare_failed_candidate_quarantine"
try:
    b.build(bad,component_version="1.21.5.5.6"); raise AssertionError
except RouteSpecificHandlerPreparationError as e:
    assert "work_queue_fingerprint_mismatch" in str(e)
changed=dict(q); changed["handler_kind"]="stable_lineage_admission_precheck"
assert "handler_preparation_fingerprint_mismatch" in b.verify(changed).reasons
false=dict(q); false["handler_kind"]="stable_lineage_admission_precheck"
false.pop("handler_preparation_fingerprint"); false["handler_preparation_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "handler_kind_mismatch" in b.verify(false).reasons
mut=dict(a); mut["handler_can_mutate"]=True
mut.pop("handler_preparation_fingerprint"); mut["handler_preparation_fingerprint"]=hashlib.sha256(c(mut)).hexdigest()
assert "handler_can_mutate_must_be_false" in b.verify(mut).reasons
cmd=dict(a); cmd["commands"]=["git status"]
cmd.pop("handler_preparation_fingerprint"); cmd["handler_preparation_fingerprint"]=hashlib.sha256(c(cmd)).hexdigest()
assert "commands_must_be_empty" in b.verify(cmd).reasons
authority=dict(a); authority["promotion_authority"]=True
authority.pop("handler_preparation_fingerprint"); authority["handler_preparation_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "promotion_authority_must_be_false" in b.verify(authority).reasons
print(json.dumps({
 "admission_work_gets_admission_precheck":"pass",
 "quarantine_work_gets_quarantine_precheck":"pass",
 "hold_work_gets_recheck_preparation":"pass",
 "handler_preparation_is_deterministic":"pass",
 "tampered_work_item_rejected":"pass",
 "handler_tamper_detected":"pass",
 "resealed_wrong_handler_rejected":"pass",
 "mutation_capability_rejected":"pass",
 "command_injection_rejected":"pass",
 "authority_escalation_rejected":"pass"
},indent=2))
