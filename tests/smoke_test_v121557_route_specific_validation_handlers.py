import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.route_specific_validation_handlers import RouteSpecificValidationHandlers

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
PARENT="7da7c23329f5b0651cd6c954cb41fdaa4ae86b28"
CANDIDATE="9"*40

def prep(work,handler,checks):
    p={"schema_version":1,"component_version":"1.21.5.5.6","source":"outcome_work_queue_planner",
       "work_queue_fingerprint":"a"*64,"candidate_sha":CANDIDATE,"candidate_version":"future",
       "candidate_branch":"agent/future","verified_parent_sha":PARENT,"validation_status":"completed",
       "validation_conclusion":"success","validation_run":190,"validation_number":190,"failed_step":"",
       "work_item_kind":work,"handler_kind":handler,"required_checks":checks,"handler_state":"prepared",
       "handler_can_mutate":False,"commands":[],"write_actions":[],"repository_action_performed":False,
       "lineage_mutation_performed":False,"learning_mutation_performed":False,"dedupe_key":"b"*64,
       "execution_authority":False,"file_modification_authority":False,"branch_creation_authority":False,
       "staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
    p["handler_preparation_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p

admission_checks=["candidate_sha_matches_work_item","parent_sha_is_verified_stable","validation_status_completed","validation_conclusion_success","admission_record_fingerprint_required"]
quarantine_checks=["candidate_sha_matches_work_item","parent_sha_is_verified_stable","validation_status_completed","validation_conclusion_non_success","failed_step_present","quarantine_record_fingerprint_required"]
hold_checks=["candidate_sha_matches_work_item","candidate_branch_matches_work_item","exact_commit_validation_must_be_refetched","no_stability_assumption_before_success"]

b=RouteSpecificValidationHandlers()
a=b.run(prep("prepare_stable_lineage_admission","stable_lineage_admission_precheck",admission_checks),
        {"candidate_sha":CANDIDATE,"candidate_branch":"agent/future","verified_parent_sha":PARENT,
         "validation_status":"completed","validation_conclusion":"success","admission_record_fingerprint":"c"*64},
        component_version="1.21.5.5.7")
assert b.verify(a).ok and a["validation_passed"] is True
q=b.run(prep("prepare_failed_candidate_quarantine","failed_candidate_quarantine_precheck",quarantine_checks),
        {"candidate_sha":CANDIDATE,"candidate_branch":"agent/future","verified_parent_sha":PARENT,
         "validation_status":"completed","validation_conclusion":"failure","failed_step":"Run smoke tests",
         "quarantine_record_fingerprint":"d"*64},component_version="1.21.5.5.7")
assert b.verify(q).ok and q["validation_passed"] is True
h=b.run(prep("recheck_exact_candidate_validation","candidate_validation_recheck_preparation",hold_checks),
        {"candidate_sha":CANDIDATE,"candidate_branch":"agent/future","validation_status":"in_progress",
         "validation_conclusion":"","exact_commit_refetched":True,"claims_verified_stable":False},
        component_version="1.21.5.5.7")
assert b.verify(h).ok and h["validation_passed"] is True
bad=b.run(prep("prepare_stable_lineage_admission","stable_lineage_admission_precheck",admission_checks),
          {"candidate_sha":CANDIDATE,"candidate_branch":"agent/future","verified_parent_sha":PARENT,
           "validation_status":"completed","validation_conclusion":"failure","admission_record_fingerprint":"c"*64},
          component_version="1.21.5.5.7")
assert b.verify(bad).ok and bad["validation_passed"] is False
assert "validation_conclusion_success" in bad["failed_checks"]
tampered=dict(a); tampered["validation_passed"]=False
assert "handler_validation_fingerprint_mismatch" in b.verify(tampered).reasons
false=dict(bad); false["validation_passed"]=True
false.pop("handler_validation_fingerprint"); false["handler_validation_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "validation_pass_false_claim" in b.verify(false).reasons
cmd=dict(a); cmd["commands"]=["git push"]
cmd.pop("handler_validation_fingerprint"); cmd["handler_validation_fingerprint"]=hashlib.sha256(c(cmd)).hexdigest()
assert "commands_must_be_empty" in b.verify(cmd).reasons
authority=dict(a); authority["promotion_authority"]=True
authority.pop("handler_validation_fingerprint"); authority["handler_validation_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "promotion_authority_must_be_false" in b.verify(authority).reasons
print(json.dumps({
 "admission_validation_handler_passes_good_evidence":"pass",
 "quarantine_validation_handler_passes_good_evidence":"pass",
 "hold_recheck_handler_passes_good_evidence":"pass",
 "admission_handler_fails_bad_evidence":"pass",
 "validation_result_tamper_detected":"pass",
 "false_pass_claim_rejected":"pass",
 "command_injection_rejected":"pass",
 "authority_escalation_rejected":"pass"
},indent=2))
