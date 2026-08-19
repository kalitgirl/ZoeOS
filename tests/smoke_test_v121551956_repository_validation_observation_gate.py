import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.repository_validation_observation_gate import RepositoryValidationObservationGate,RepositoryValidationObservationGateError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def packet():
 p={"schema_version":1,"component_version":"1.21.5.5.19.55","record_kind":"zoeos_repository_validation_pr_orchestration_preparation","guarded_push_fingerprint":"a"*64,"repository_full_name":"kalitgirl/ZoeOS","remote_name":"origin","remote_url":"https://github.com/kalitgirl/ZoeOS.git","base_branch":"main","head_branch":"agent/evolution-safe-step","exact_head_sha":"8e3aca7918cd34624cacdf23c18d213902258cce","previous_head":"a9fddd1b1522d62f3b6e114fe79e56389307daad","workflow_name":"ZoeOS runtime validation","validation_required_on_exact_head":True,"validation_success_required_before_merge":True,"pr_required":True,"pr_title":"validation","pr_body":"validate exact head","draft_pr_recommended":True,"merge_permitted_by_packet":False,"promotion_permitted_by_packet":False,"release_permitted_by_packet":False,"force_push_permitted":False,"branch_deletion_permitted":False,"orchestration_preparation_only":True,"network_action_performed":False,"repository_action_performed":False,"pr_created":False,"workflow_triggered":False,"merge_performed":False,"promotion_performed":False}
 p["orchestration_preparation_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p
def evidence(conclusion="success"): return {"repository_full_name":"kalitgirl/ZoeOS","workflow_name":"ZoeOS runtime validation","head_sha":"8e3aca7918cd34624cacdf23c18d213902258cce","status":"completed","conclusion":conclusion,"run_id":32290859880,"run_number":259}
g=RepositoryValidationObservationGate()
s=g.observe(packet(),evidence(),component_version="1.21.5.5.19.56"); assert g.verify(s).ok and s["evolution_outcome"]=="success" and s["merge_authorized_by_observation"] is False
f=g.observe(packet(),evidence("failure"),component_version="1.21.5.5.19.56"); assert g.verify(f).ok and f["evolution_outcome"]=="failure"
assert g.observe(packet(),evidence(),component_version="1.21.5.5.19.56")["validation_observation_fingerprint"]==s["validation_observation_fingerprint"]
for field,value,needle in [("head_sha","0"*40,"exact_head_mismatch"),("workflow_name","Other","workflow_mismatch"),("repository_full_name","other/repo","repository_mismatch"),("status","in_progress","validation_not_completed"),("conclusion","cancelled","validation_conclusion_unsupported")]:
 e=evidence(); e[field]=value
 try: g.observe(packet(),e,component_version="1.21.5.5.19.56"); raise AssertionError
 except RepositoryValidationObservationGateError as exc: assert needle in str(exc)
tam=packet(); tam["exact_head_sha"]="0"*40
try: g.observe(tam,evidence(),component_version="1.21.5.5.19.56"); raise AssertionError
except RepositoryValidationObservationGateError as exc: assert "orchestration_preparation_fingerprint_mismatch" in str(exc)
changed=dict(s); changed["validation_run_number"]=260; assert "validation_observation_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(s); false["merge_performed"]=True; false.pop("validation_observation_fingerprint"); false["validation_observation_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "merge_performed_must_be_false" in g.verify(false).reasons
print(json.dumps({"successful_validation_becomes_positive_learning_evidence":"pass","failed_validation_becomes_negative_learning_evidence":"pass","deterministic_observation":"pass","exact_head_mismatch_rejected":"pass","workflow_mismatch_rejected":"pass","repository_mismatch_rejected":"pass","unfinished_validation_rejected":"pass","unsupported_conclusion_rejected":"pass","orchestration_packet_tamper_rejected":"pass","observation_tamper_detected":"pass","false_merge_claim_rejected":"pass"},indent=2))
