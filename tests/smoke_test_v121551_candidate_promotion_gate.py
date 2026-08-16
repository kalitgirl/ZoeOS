import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.candidate_promotion_gate import CandidatePromotionGate,CandidatePromotionGateError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
PARENT="594299524d739fe8b887b5c2ddf01182f8fcf90a"; CAND="c4945180c30d569be8e70995ab8977857c1285dd"; BR="agent/cognitive-v1-21-5-6-lineage-branch-action-receipt"
b=CandidatePromotionGate()
def make(status,conclusion="",run=0,num=0): return b.build(verified_parent_sha=PARENT,candidate_sha=CAND,candidate_branch=BR,validation_status=status,validation_conclusion=conclusion,validation_run=run,validation_number=num,component_version="1.21.5.5.1")
missing=make("missing"); assert b.verify(missing).ok and missing["candidate_promotable"] is False and missing["hold_reason"]=="repository_validation_not_observed"
inprog=make("in_progress",run=31960000000,num=183); assert b.verify(inprog).ok and inprog["candidate_promotable"] is False
failed=make("completed","failure",31960000001,183); assert b.verify(failed).ok and failed["next_safe_action"]=="quarantine_or_repair_candidate"
success=make("completed","success",31960000002,183); assert b.verify(success).ok and success["candidate_promotable"] is True and success["candidate_is_verified_stable"] is True
assert make("completed","success",31960000002,183)["promotion_gate_fingerprint"]==success["promotion_gate_fingerprint"]
try: make("in_progress","success",31960000002,183); raise AssertionError
except CandidatePromotionGateError as e: assert "noncompleted_validation_must_not_have_conclusion" in str(e)
try: b.build(verified_parent_sha=PARENT,candidate_sha=PARENT,candidate_branch=BR,validation_status="missing",validation_conclusion="",component_version="1.21.5.5.1"); raise AssertionError
except CandidatePromotionGateError as e: assert "candidate_must_differ_from_parent" in str(e)
changed=dict(missing); changed["candidate_promotable"]=True; assert "promotion_gate_fingerprint_mismatch" in b.verify(changed).reasons
false=dict(missing); false["candidate_promotable"]=True; false["candidate_is_verified_stable"]=True; false.pop("promotion_gate_fingerprint"); false["promotion_gate_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); v=b.verify(false); assert "candidate_promotable_false_claim" in v.reasons and "candidate_stable_false_claim" in v.reasons
auth=dict(success); auth["promotion_authority"]=True; auth.pop("promotion_gate_fingerprint"); auth["promotion_gate_fingerprint"]=hashlib.sha256(c(auth)).hexdigest(); assert "promotion_authority_must_be_false" in b.verify(auth).reasons
print(json.dumps({"missing_checks_hold_candidate":"pass","in_progress_checks_hold_candidate":"pass","failed_checks_hold_candidate":"pass","completed_success_is_eligible":"pass","gate_is_deterministic":"pass","incomplete_success_claim_rejected":"pass","same_parent_child_rejected":"pass","gate_tamper_detected":"pass","resealed_false_promotion_rejected":"pass","promotion_authority_escalation_rejected":"pass"},indent=2))
