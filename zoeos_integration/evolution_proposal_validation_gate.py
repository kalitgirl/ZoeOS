from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
class EvolutionProposalValidationGateError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class EvolutionProposalValidationGate:
    PROTECTED={"canonical_zoe_identity","single_zoe_avatar","owner_authorization_boundary","stable_validation_gate","no_destructive_unreviewed_changes"}
    def validate(self,p,*,max_adaptive_risk=.60,min_confidence=.55,min_reversibility=.70,min_testability=.75,component_version):
        p=dict(p or {}); reasons=[]
        fp=str(p.get("evolution_reduction_proposal_fingerprint") or ""); m=dict(p); m.pop("evolution_reduction_proposal_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("proposal_schema_version")
        if len(fp)!=64: reasons.append("proposal_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("proposal_fingerprint_mismatch")
        if not self.PROTECTED.issubset(set(p.get("protected_invariants") or [])): reasons.append("protected_invariants_missing")
        c=dict(p.get("selected_candidate") or {})
        if not c.get("candidate_id"): reasons.append("selected_candidate_required")
        if not c.get("required_tests"): reasons.append("required_tests_missing")
        if not str(c.get("rollback_plan") or "").strip(): reasons.append("rollback_plan_missing")
        if set(c.get("touches_invariants") or []) & self.PROTECTED: reasons.append("protected_invariant_change_forbidden")
        risk=float(c.get("adaptive_risk",1)); conf=float(c.get("confidence",0)); rev=float(c.get("reversibility",0)); test=float(c.get("testability",0))
        if risk>max_adaptive_risk: reasons.append("adaptive_risk_above_threshold")
        if conf<min_confidence: reasons.append("confidence_below_threshold")
        if rev<min_reversibility: reasons.append("reversibility_below_threshold")
        if test<min_testability: reasons.append("testability_below_threshold")
        for k in ("raw_journal_not_required_by_bridge","reduction_must_be_verified","requires_tests_and_rollback","requires_independent_validation_before_execution","proposal_only"):
            if p.get(k) is not True: reasons.append(k+"_required")
        for k in ("repository_action_performed","code_modified","project_command_executed","branch_created","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if p.get(k) is not False: reasons.append(k+"_must_be_false")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise EvolutionProposalValidationGateError("|".join(reasons))
        d={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_evolution_proposal_validation_decision","proposal_fingerprint":fp,"candidate_id":c["candidate_id"],"adaptive_risk":round(risk,6),"confidence":round(conf,6),"reversibility":round(rev,6),"testability":round(test,6),"required_tests":list(c["required_tests"]),"rollback_plan":str(c["rollback_plan"]),"thresholds":{"max_adaptive_risk":max_adaptive_risk,"min_confidence":min_confidence,"min_reversibility":min_reversibility,"min_testability":min_testability},"protected_invariants_verified":True,"tests_verified_present":True,"rollback_verified_present":True,"risk_threshold_verified":True,"quality_thresholds_verified":True,"execution_preparation_permitted_next":True,"validation_only":True,"repository_action_performed":False,"code_modified":False,"project_command_executed":False,"branch_created":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
        d["proposal_validation_fingerprint"]=_h(_c(d)); return d
    @staticmethod
    def verify(d):
        d=dict(d or {}); reasons=[]; fp=str(d.get("proposal_validation_fingerprint") or ""); m=dict(d); m.pop("proposal_validation_fingerprint",None)
        if d.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("proposal_validation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("proposal_validation_fingerprint_mismatch")
        for k in ("protected_invariants_verified","tests_verified_present","rollback_verified_present","risk_threshold_verified","quality_thresholds_verified","execution_preparation_permitted_next","validation_only"):
            if d.get(k) is not True: reasons.append(k+"_required")
        for k in ("repository_action_performed","code_modified","project_command_executed","branch_created","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if d.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
