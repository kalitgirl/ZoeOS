from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
class CandidateValidationOutcomeRouterError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class CandidateValidationOutcomeRouter:
    TERMINAL_FAILURES={"failure","cancelled","timed_out","neutral","skipped","action_required","stale"}
    def build(self,*,verified_parent_sha,candidate_sha,candidate_branch,validation_status,
              validation_conclusion="",validation_run=0,validation_number=0,failed_step="",component_version):
        r=[]; parent=str(verified_parent_sha or "").strip(); candidate=str(candidate_sha or "").strip()
        branch=str(candidate_branch or "").strip(); status=str(validation_status or "").strip()
        conclusion=str(validation_conclusion or "").strip(); run=int(validation_run or 0); number=int(validation_number or 0)
        step=str(failed_step or "").strip()
        if len(parent)!=40:r.append("verified_parent_sha_required")
        if len(candidate)!=40:r.append("candidate_sha_required")
        if parent==candidate and parent:r.append("candidate_must_differ_from_parent")
        if not branch:r.append("candidate_branch_required")
        if status not in {"missing","queued","in_progress","completed"}:r.append("invalid_validation_status")
        if status=="completed":
            if conclusion not in {"success"}|self.TERMINAL_FAILURES:r.append("invalid_validation_conclusion")
            if run<=0:r.append("validation_run_required")
            if number<=0:r.append("validation_number_required")
            if conclusion!="success" and not step:r.append("failed_step_required_for_non_success")
        else:
            if conclusion:r.append("incomplete_validation_must_not_have_conclusion")
            if step:r.append("incomplete_validation_must_not_have_failed_step")
        if not str(component_version or "").strip():r.append("component_version_required")
        r=tuple(dict.fromkeys(r))
        if r: raise CandidateValidationOutcomeRouterError("|".join(r))
        if status=="completed" and conclusion=="success": route,reason="admit_candidate","exact_candidate_validation_succeeded"
        elif status=="completed": route,reason="quarantine_candidate","exact_candidate_validation_not_successful"
        else: route,reason="hold_candidate","exact_candidate_validation_not_complete"
        evidence={"verified_parent_sha":parent,"candidate_sha":candidate,"candidate_branch":branch,
                  "validation_status":status,"validation_conclusion":conclusion,"validation_run":run,
                  "validation_number":number,"failed_step":step}
        out={"schema_version":1,"component_version":str(component_version),
             "decision_kind":"candidate_validation_outcome_route",**evidence,"route":route,"route_reason":reason,
             "candidate_is_verified_stable":route=="admit_candidate","candidate_is_quarantined":route=="quarantine_candidate",
             "candidate_is_held":route=="hold_candidate","learning_evidence_available":route=="quarantine_candidate",
             "requires_exact_candidate_success":True,"missing_or_incomplete_is_not_success":True,
             "non_success_terminal_is_not_success":True,"decision_advisory_only":True,
             "evidence_dedupe_key":_h(_c(evidence)),"repository_action_performed":False,
             "execution_authority":False,"file_modification_authority":False,"branch_creation_authority":False,
             "staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
        out["outcome_router_fingerprint"]=_h(_c(out)); return out
    @staticmethod
    def verify(o):
        o=dict(o or {}); r=[]; fp=str(o.get("outcome_router_fingerprint") or ""); m=dict(o); m.pop("outcome_router_fingerprint",None)
        if o.get("schema_version")!=1:r.append("schema_version")
        if len(fp)!=64:r.append("outcome_router_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("outcome_router_fingerprint_mismatch")
        status=o.get("validation_status"); conclusion=o.get("validation_conclusion")
        expected=("admit_candidate" if status=="completed" and conclusion=="success" else
                  "quarantine_candidate" if status=="completed" else "hold_candidate")
        if o.get("route")!=expected:r.append("route_mismatch")
        if o.get("candidate_is_verified_stable") is not (expected=="admit_candidate"):r.append("verified_stable_false_claim")
        if o.get("candidate_is_quarantined") is not (expected=="quarantine_candidate"):r.append("quarantine_false_claim")
        if o.get("candidate_is_held") is not (expected=="hold_candidate"):r.append("hold_false_claim")
        if o.get("learning_evidence_available") is not (expected=="quarantine_candidate"):r.append("learning_evidence_false_claim")
        for k in ("requires_exact_candidate_success","missing_or_incomplete_is_not_success","non_success_terminal_is_not_success","decision_advisory_only"):
            if o.get(k) is not True:r.append(k+"_required")
        for k in ("repository_action_performed","execution_authority","file_modification_authority","branch_creation_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if o.get(k) is not False:r.append(k+"_must_be_false")
        return Verification(not r,tuple(dict.fromkeys(r)))
