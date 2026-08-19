import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.repository_validation_pr_orchestration_preparation_gate import RepositoryValidationPROrchestrationPreparationGate,RepositoryValidationPROrchestrationPreparationGateError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def receipt():
    r={"schema_version":1,"component_version":"1.21.5.5.19.54","record_kind":"zoeos_evolution_guarded_non_force_push_receipt","push_preparation_fingerprint":"a"*64,"candidate_id":"small-reversible-step","commit_sha":"8e3aca7918cd34624cacdf23c18d213902258cce","previous_head":"a9fddd1b1522d62f3b6e114fe79e56389307daad","remote_name":"origin","remote_url":"https://github.com/kalitgirl/ZoeOS.git","target_branch":"agent/evolution-safe-step","remote_tip_before_push":"a9fddd1b1522d62f3b6e114fe79e56389307daad","remote_tip_after_push":"8e3aca7918cd34624cacdf23c18d213902258cce","push_performed":True,"remote_tip_verified":True,"non_force_push_verified":True,"remote_branch_deletion_not_used":True,"repository_clean_after_push_verified":True,"force_push_used":False,"merge_performed":False,"promotion_performed":False}
    r["guarded_push_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r

g=RepositoryValidationPROrchestrationPreparationGate()
p=g.prepare(receipt(),repository_full_name="kalitgirl/ZoeOS",base_branch="main",workflow_name="ZoeOS runtime validation",component_version="1.21.5.5.19.55")
assert g.verify(p).ok
assert p["exact_head_sha"]==receipt()["commit_sha"]
assert p["pr_required"] is True and p["pr_created"] is False
assert p["merge_permitted_by_packet"] is False
assert g.prepare(receipt(),repository_full_name="kalitgirl/ZoeOS",base_branch="main",workflow_name="ZoeOS runtime validation",component_version="1.21.5.5.19.55")["orchestration_preparation_fingerprint"]==p["orchestration_preparation_fingerprint"]

bad=receipt(); bad["remote_tip_after_push"]="0"*40; bad.pop("guarded_push_fingerprint"); bad["guarded_push_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: g.prepare(bad,repository_full_name="kalitgirl/ZoeOS",base_branch="main",workflow_name="ZoeOS runtime validation",component_version="1.21.5.5.19.55"); raise AssertionError
except RepositoryValidationPROrchestrationPreparationGateError as e: assert "remote_tip_after_push_mismatch" in str(e)

bad=receipt(); bad["force_push_used"]=True; bad.pop("guarded_push_fingerprint"); bad["guarded_push_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: g.prepare(bad,repository_full_name="kalitgirl/ZoeOS",base_branch="main",workflow_name="ZoeOS runtime validation",component_version="1.21.5.5.19.55"); raise AssertionError
except RepositoryValidationPROrchestrationPreparationGateError as e: assert "force_push_used_must_be_false" in str(e)

try: g.prepare(receipt(),repository_full_name="badrepo",base_branch="main",workflow_name="ZoeOS runtime validation",component_version="1.21.5.5.19.55"); raise AssertionError
except RepositoryValidationPROrchestrationPreparationGateError as e: assert "repository_full_name_invalid" in str(e)

same=receipt(); same["target_branch"]="main"; same.pop("guarded_push_fingerprint"); same["guarded_push_fingerprint"]=hashlib.sha256(c(same)).hexdigest()
try: g.prepare(same,repository_full_name="kalitgirl/ZoeOS",base_branch="main",workflow_name="ZoeOS runtime validation",component_version="1.21.5.5.19.55"); raise AssertionError
except RepositoryValidationPROrchestrationPreparationGateError as e: assert "head_must_differ_from_base" in str(e) or "protected_head_branch_rejected" in str(e)

tam=receipt(); tam["commit_sha"]="0"*40
try: g.prepare(tam,repository_full_name="kalitgirl/ZoeOS",base_branch="main",workflow_name="ZoeOS runtime validation",component_version="1.21.5.5.19.55"); raise AssertionError
except RepositoryValidationPROrchestrationPreparationGateError as e: assert "guarded_push_fingerprint_mismatch" in str(e)

changed=dict(p); changed["pr_created"]=True
assert "orchestration_preparation_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(p); false["merge_performed"]=True; false.pop("orchestration_preparation_fingerprint"); false["orchestration_preparation_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "merge_performed_must_be_false" in g.verify(false).reasons

print(json.dumps({"valid_push_receipt_prepares_orchestration":"pass","deterministic_packet":"pass","exact_head_bound":"pass","remote_tip_mismatch_rejected":"pass","force_push_receipt_rejected":"pass","invalid_repository_name_rejected":"pass","protected_or_same_head_branch_rejected":"pass","push_receipt_tamper_rejected":"pass","packet_tamper_detected":"pass","false_merge_claim_rejected":"pass"},indent=2))
