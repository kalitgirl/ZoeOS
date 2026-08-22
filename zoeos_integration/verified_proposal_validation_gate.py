from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json
class VerifiedProposalValidationGateError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)
def _canonical(value): return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
def _sha256(value): return hashlib.sha256(value).hexdigest()
class VerifiedProposalValidationGate:
    PROTECTED_INVARIANTS={"canonical_zoe_identity","single_zoe_avatar","owner_authorization_boundary","stable_validation_gate","no_destructive_unreviewed_changes"}
    def validate(self, ranking, *, max_adaptive_risk=0.60, min_confidence=0.55, min_reversibility=0.70, min_testability=0.75, component_version):
        r=dict(ranking or {}); reasons=[]
        fp=str(r.get("proposal_ranking_fingerprint") or ""); material=dict(r); material.pop("proposal_ranking_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("ranking_schema_version")
        if len(fp)!=64: reasons.append("proposal_ranking_fingerprint_missing")
        elif _sha256(_canonical(material))!=fp: reasons.append("proposal_ranking_fingerprint_mismatch")
        if r.get("ranking_only") is not True: reasons.append("ranking_only_required")
        if r.get("execution_authorized") is not False: reasons.append("execution_authorized_must_be_false")
        if not self.PROTECTED_INVARIANTS.issubset(set(r.get("protected_invariants") or [])): reasons.append("protected_invariants_missing")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        candidate=dict(r.get("selected_candidate") or {})
        if not candidate.get("candidate_id"): reasons.append("selected_candidate_required")
        tests=[str(x).strip() for x in (candidate.get("required_tests") or []) if str(x).strip()]
        rollback=str(candidate.get("rollback_plan") or "").strip()
        if not tests: reasons.append("required_tests_missing")
        if not rollback: reasons.append("rollback_plan_missing")
        if set(candidate.get("touches_invariants") or []) & self.PROTECTED_INVARIANTS: reasons.append("protected_invariant_change_forbidden")
        adaptive_risk=float(candidate.get("adaptive_risk",1)); confidence=float(candidate.get("confidence",0)); reversibility=float(candidate.get("reversibility",0)); testability=float(candidate.get("testability",0))
        if adaptive_risk>max_adaptive_risk: reasons.append("adaptive_risk_above_threshold")
        if confidence<min_confidence: reasons.append("confidence_below_threshold")
        if reversibility<min_reversibility: reasons.append("reversibility_below_threshold")
        if testability<min_testability: reasons.append("testability_below_threshold")
        for key in ("network_action_performed","repository_action_performed","project_command_executed","code_modified"):
            if r.get(key) is not False: reasons.append(key+"_must_be_false")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise VerifiedProposalValidationGateError("|".join(reasons))
        d={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_verified_proposal_validation_decision","source_proposal_ranking_fingerprint":r["proposal_ranking_fingerprint"],"candidate_id":candidate["candidate_id"],"adaptive_risk":round(adaptive_risk,6),"confidence":round(confidence,6),"reversibility":round(reversibility,6),"testability":round(testability,6),"required_tests":tests,"rollback_plan":rollback,"thresholds":{"max_adaptive_risk":float(max_adaptive_risk),"min_confidence":float(min_confidence),"min_reversibility":float(min_reversibility),"min_testability":float(min_testability)},"protected_invariants_verified":True,"tests_verified_present":True,"rollback_verified_present":True,"risk_threshold_verified":True,"quality_thresholds_verified":True,"execution_preparation_permitted_next":True,"validation_only":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"code_modified":False}
        d["proposal_validation_fingerprint"]=_sha256(_canonical(d)); return d
    @staticmethod
    def verify(d):
        d=dict(d or {}); reasons=[]; fp=str(d.get("proposal_validation_fingerprint") or ""); material=dict(d); material.pop("proposal_validation_fingerprint",None)
        if d.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("proposal_validation_fingerprint_missing")
        elif _sha256(_canonical(material))!=fp: reasons.append("proposal_validation_fingerprint_mismatch")
        for key in ("protected_invariants_verified","tests_verified_present","rollback_verified_present","risk_threshold_verified","quality_thresholds_verified","execution_preparation_permitted_next","validation_only"):
            if d.get(key) is not True: reasons.append(key+"_required")
        for key in ("network_action_performed","repository_action_performed","project_command_executed","code_modified"):
            if d.get(key) is not False: reasons.append(key+"_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
