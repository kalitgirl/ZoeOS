from dataclasses import dataclass,asdict
import hashlib,json
from .recurring_ci_failure_planner import RecurringCIFailurePlanner
class ReviewBoundCIHardeningApprovalError(ValueError): pass
@dataclass(frozen=True)
class Verification:
 ok:bool
 reasons:tuple[str,...]=()
 def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _s(v): return hashlib.sha256(v).hexdigest()
class ReviewBoundCIHardeningApproval:
 def build(self,result,*,proposal_id,reviewer_id,decision,review_note="",component_version):
  r=dict(result or {}); reasons=list(RecurringCIFailurePlanner.verify(r).reasons); reviewer=str(reviewer_id or "").strip(); wanted=str(proposal_id or "").strip()
  if not reviewer: reasons.append("reviewer_id_required")
  if not wanted: reasons.append("proposal_id_required")
  if decision not in {"approved","rejected"}: reasons.append("decision_must_be_approved_or_rejected")
  if not str(component_version or "").strip(): reasons.append("component_version_required")
  matches=[dict(p) for p in (r.get("proposals") or []) if str(p.get("proposal_id") or "")==wanted]
  if len(matches)!=1: reasons.append("proposal_must_exist_exactly_once")
  reasons=tuple(dict.fromkeys(reasons))
  if reasons: raise ReviewBoundCIHardeningApprovalError("|".join(reasons))
  p=matches[0]
  if p.get("proposal_kind")!="review_ci_hardening_for_recurring_failure": raise ReviewBoundCIHardeningApprovalError("ci_hardening_proposal_kind_required")
  if p.get("required_review") is not True: raise ReviewBoundCIHardeningApprovalError("proposal_review_required")
  if p.get("advisory_only") is not True: raise ReviewBoundCIHardeningApprovalError("proposal_must_be_advisory")
  if p.get("executable") is not False: raise ReviewBoundCIHardeningApprovalError("proposal_must_be_non_executable")
  if list(p.get("commands") or []): raise ReviewBoundCIHardeningApprovalError("proposal_commands_must_be_empty")
  out={"schema_version":1,"component_version":str(component_version),"source":"recurring_ci_failure_planner","planner_fingerprint":r["planner_fingerprint"],"summary_fingerprint":r["summary_fingerprint"],"proposal_id":wanted,"proposal_fingerprint":_s(_c(p)),"lesson_key":p["lesson_key"],"failed_step":p["failed_step"],"distinct_run_count":int(p["distinct_run_count"]),"head_shas":list(p.get("head_shas") or []),"reviewer_id":reviewer,"decision":decision,"review_note":str(review_note or ""),"approved_for_investigation_plan_preparation":decision=="approved","investigation_plan_preparation_only":True,"review_required_before_any_code_change":True,"advisory_only":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_modified_code":False,"claims_executed":False,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}
  out["review_binding_fingerprint"]=_s(_c(out)); return out
 @staticmethod
 def verify(b):
  b=dict(b or {}); x=[]; fp=str(b.get("review_binding_fingerprint") or ""); m=dict(b); m.pop("review_binding_fingerprint",None)
  if b.get("schema_version")!=1: x.append("schema_version")
  if len(fp)!=64: x.append("review_binding_fingerprint_missing")
  elif _s(_c(m))!=fp: x.append("review_binding_fingerprint_mismatch")
  approved=b.get("decision")=="approved"
  if b.get("approved_for_investigation_plan_preparation") is not approved: x.append("approval_state_mismatch")
  if b.get("investigation_plan_preparation_only") is not True: x.append("investigation_plan_preparation_only_required")
  if b.get("review_required_before_any_code_change") is not True: x.append("future_review_requirement_missing")
  for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority","claims_modified_code","claims_executed","claims_staged","claims_pushed","claims_merged","claims_promoted"):
   if b.get(k) is not False: x.append(k+"_must_be_false")
  return Verification(not x,tuple(dict.fromkeys(x)))
