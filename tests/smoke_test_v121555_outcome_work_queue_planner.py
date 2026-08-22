import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.outcome_work_queue_planner import OutcomeWorkQueuePlanner,OutcomeWorkQueuePlannerError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
PARENT="6ae41de361ab40f44464bc42a86c732df70103ea"
def intake(kind):
    route={"verified_candidate_admission_intake":"admit_candidate","failed_candidate_learning_intake":"quarantine_candidate","candidate_hold_intake":"hold_candidate"}[kind]
    status="completed" if route!="hold_candidate" else "in_progress"
    conclusion="success" if route=="admit_candidate" else ("failure" if route=="quarantine_candidate" else "")
    i={"schema_version":1,"component_version":"1.21.5.5.4","source":"candidate_validation_outcome_router","outcome_router_fingerprint":"a"*64,"verified_parent_sha":PARENT,"candidate_sha":"9"*40,"candidate_branch":"agent/future","candidate_version":"future","validation_status":status,"validation_conclusion":conclusion,"validation_run":187 if status=="completed" else 0,"validation_number":188 if status=="completed" else 0,"failed_step":"Run ZoeOS regression smoke tests" if route=="quarantine_candidate" else "","route":route,"intake_kind":kind,"next_safe_action":"x","eligible_for_lineage_admission":route=="admit_candidate","learning_evidence_only":route=="quarantine_candidate","mutation_performed":False,"repository_action_performed":False,"intake_evidence_only":True,"dedupe_key":"b"*64,"execution_authority":False,"file_modification_authority":False,"branch_creation_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
    i["outcome_intake_fingerprint"]=hashlib.sha256(c(i)).hexdigest(); return i
b=OutcomeWorkQueuePlanner()
a=b.build(intake("verified_candidate_admission_intake"),component_version="1.21.5.5.5"); assert b.verify(a).ok and a["work_item_kind"]=="prepare_stable_lineage_admission"
q=b.build(intake("failed_candidate_learning_intake"),component_version="1.21.5.5.5"); assert b.verify(q).ok and q["priority"]=="high"
h=b.build(intake("candidate_hold_intake"),component_version="1.21.5.5.5"); assert b.verify(h).ok and h["work_item_kind"]=="recheck_exact_candidate_validation"
a2=b.build(intake("verified_candidate_admission_intake"),component_version="1.21.5.5.5"); assert a2["work_queue_fingerprint"]==a["work_queue_fingerprint"]
bad=intake("verified_candidate_admission_intake"); bad["intake_kind"]="failed_candidate_learning_intake"
try: b.build(bad,component_version="1.21.5.5.5"); raise AssertionError
except OutcomeWorkQueuePlannerError as e: assert "outcome_intake_fingerprint_mismatch" in str(e)
changed=dict(q); changed["work_item_kind"]="prepare_stable_lineage_admission"; assert "work_queue_fingerprint_mismatch" in b.verify(changed).reasons
false=dict(q); false["work_item_kind"]="prepare_stable_lineage_admission"; false.pop("work_queue_fingerprint"); false["work_queue_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "work_item_kind_mismatch" in b.verify(false).reasons
mut=dict(a); mut["lineage_mutation_performed"]=True; mut.pop("work_queue_fingerprint"); mut["work_queue_fingerprint"]=hashlib.sha256(c(mut)).hexdigest(); assert "lineage_mutation_performed_must_be_false" in b.verify(mut).reasons
cmd=dict(a); cmd["commands"]=["git push"]; cmd.pop("work_queue_fingerprint"); cmd["work_queue_fingerprint"]=hashlib.sha256(c(cmd)).hexdigest(); assert "commands_must_be_empty" in b.verify(cmd).reasons
authority=dict(a); authority["promotion_authority"]=True; authority.pop("work_queue_fingerprint"); authority["work_queue_fingerprint"]=hashlib.sha256(c(authority)).hexdigest(); assert "promotion_authority_must_be_false" in b.verify(authority).reasons
print(json.dumps({"admission_intake_maps_to_lineage_work":"pass","quarantine_intake_maps_to_learning_work":"pass","hold_intake_maps_to_recheck_work":"pass","planner_is_deterministic":"pass","tampered_intake_rejected":"pass","work_item_tamper_detected":"pass","resealed_wrong_work_kind_rejected":"pass","false_lineage_mutation_rejected":"pass","command_injection_rejected":"pass","authority_escalation_rejected":"pass"},indent=2))
