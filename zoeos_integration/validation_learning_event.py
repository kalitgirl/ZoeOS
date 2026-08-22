from dataclasses import dataclass,asdict
import hashlib,json
from .proof_bound_validation_result import ProofBoundValidationResult
class ValidationLearningEventError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class ValidationLearningEvent:
    def build(self,result,*,component_version):
        r=dict(result or {}); rs=list(ProofBoundValidationResult.verify(r).reasons)
        if not str(component_version or "").strip(): rs.append("component_version_required")
        rs=tuple(dict.fromkeys(rs))
        if rs: raise ValidationLearningEventError("|".join(rs))
        failures=[str(x.get("test_id") or "") for x in r.get("test_results",[]) if str(x.get("status") or "")!="passed"]
        passed=bool(r["validation_passed"]); outcome="validation_success" if passed else "validation_failure"
        lesson="validated_self_change_passed" if passed else "validated_self_change_failed:"+",".join(failures)
        action="prepare_reviewed_promotion_result" if passed else "prepare_regression_review"
        ident={"validation_result_fingerprint":r["validation_result_fingerprint"],"outcome":outcome,"failed_test_ids":failures}
        e={"schema_version":1,"component_version":str(component_version),"source":"proof_bound_validation_result","validation_result_fingerprint":r["validation_result_fingerprint"],"request_fingerprint":r["request_fingerprint"],"proof_bound_stage_readiness_fingerprint":r["proof_bound_stage_readiness_fingerprint"],"proof_bound_preflight_provenance_fingerprint":r["proof_bound_preflight_provenance_fingerprint"],"evidence_fingerprint":r["evidence_fingerprint"],"distinct_recurrence_proof_fingerprint":r["distinct_recurrence_proof_fingerprint"],"learned_recipe_fingerprint":r["learned_recipe_fingerprint"],"baseline_commit":r["baseline_commit"],"snapshot_fingerprint":r["snapshot_fingerprint"],"outcome":outcome,"lesson_key":lesson,"failed_test_ids":failures,"dedupe_contract":"validation_result_fingerprint+outcome+failed_test_ids","dedupe_key":_sha(_c(ident)),"next_safe_action":action,"next_safe_action_advisory_only":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
        e["learning_event_fingerprint"]=_sha(_c(e)); return e
    @staticmethod
    def verify(e):
        e=dict(e or {}); rs=[]; fp=str(e.get("learning_event_fingerprint") or ""); m=dict(e); m.pop("learning_event_fingerprint",None)
        if e.get("schema_version")!=1: rs.append("schema_version")
        if len(fp)!=64: rs.append("learning_event_fingerprint_missing")
        elif _sha(_c(m))!=fp: rs.append("learning_event_fingerprint_mismatch")
        for k in ("validation_result_fingerprint","request_fingerprint","proof_bound_stage_readiness_fingerprint","proof_bound_preflight_provenance_fingerprint","evidence_fingerprint","distinct_recurrence_proof_fingerprint","learned_recipe_fingerprint","dedupe_key"):
            if len(str(e.get(k) or ""))!=64: rs.append(k+"_required")
        fails=list(e.get("failed_test_ids") or [])
        if e.get("outcome")=="validation_success" and fails: rs.append("success_must_not_have_failed_tests")
        if e.get("outcome")=="validation_failure" and not fails: rs.append("failure_requires_failed_tests")
        ident={"validation_result_fingerprint":e.get("validation_result_fingerprint"),"outcome":e.get("outcome"),"failed_test_ids":fails}
        if len(str(e.get("dedupe_key") or ""))==64 and _sha(_c(ident))!=e["dedupe_key"]: rs.append("dedupe_key_mismatch")
        if e.get("next_safe_action_advisory_only") is not True: rs.append("next_safe_action_must_be_advisory")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if e.get(k) is not False: rs.append(k+"_must_be_false")
        return Verification(not rs,tuple(dict.fromkeys(rs)))
