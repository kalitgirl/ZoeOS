from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json
class ProofBoundValidationResultError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class ProofBoundValidationResult:
    REQUIRED_FORBIDDEN=frozenset({"execute_manifest_commands","execute_shell_from_project_data","stage_undeclared_files","skip_declared_tests","force_push","merge_without_validation","claim_success_before_tests_pass"})
    @staticmethod
    def verify_request(r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("request_fingerprint") or ""); m=dict(r); m.pop("request_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("request_schema_version")
        if len(fp)!=64: reasons.append("request_fingerprint_missing")
        elif _sha(_c(m))!=fp: reasons.append("request_fingerprint_mismatch")
        if r.get("proof_bound_stage_readiness_checked") is not True: reasons.append("proof_bound_stage_readiness_checked_required")
        if len(str(r.get("proof_bound_stage_readiness_fingerprint") or ""))!=64: reasons.append("proof_bound_stage_readiness_fingerprint_required")
        if not ProofBoundValidationResult.REQUIRED_FORBIDDEN.issubset(set(r.get("forbidden_operations") or [])): reasons.append("forbidden_operations_incomplete")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority","claims_staged","claims_pushed","claims_merged","claims_promoted"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    def build(self,request,*,observed_baseline_commit,observed_snapshot_fingerprint,test_results,component_version):
        r=dict(request or {}); reasons=list(self.verify_request(r)); baseline=str(observed_baseline_commit or '').strip(); snapshot=str(observed_snapshot_fingerprint or '').strip()
        if baseline!=str(r.get("baseline_commit") or ''): reasons.append("observed_baseline_commit_mismatch")
        if snapshot!=str(r.get("snapshot_fingerprint") or ''): reasons.append("observed_snapshot_fingerprint_mismatch")
        if not str(component_version or '').strip(): reasons.append("component_version_required")
        required=tuple(r.get("required_test_ids") or []); rows={}
        for raw in test_results or []:
            row=dict(raw or {}); tid=str(row.get("test_id") or '').strip(); status=str(row.get("status") or '').strip()
            if not tid: reasons.append("test_id_required"); continue
            if tid in rows: reasons.append("duplicate_test_result:"+tid); continue
            if tid not in required: reasons.append("undeclared_test_result:"+tid)
            if status not in {"passed","failed","not_run"}: reasons.append("invalid_test_status:"+tid)
            rows[tid]={"test_id":tid,"status":status}
        for tid in required:
            if tid not in rows: reasons.append("missing_test_result:"+tid)
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise ProofBoundValidationResultError('|'.join(reasons))
        ordered=[rows[x] for x in required]; passed=bool(required) and all(x["status"]=="passed" for x in ordered)
        out={"schema_version":1,"component_version":str(component_version),"request_fingerprint":r["request_fingerprint"],"proof_bound_stage_readiness_fingerprint":r["proof_bound_stage_readiness_fingerprint"],"proof_bound_preflight_provenance_fingerprint":r["proof_bound_preflight_provenance_fingerprint"],"evidence_fingerprint":r["evidence_fingerprint"],"distinct_recurrence_proof_fingerprint":r["distinct_recurrence_proof_fingerprint"],"learned_recipe_fingerprint":r["learned_recipe_fingerprint"],"baseline_commit":baseline,"snapshot_fingerprint":snapshot,"required_test_ids":list(required),"test_results":ordered,"validation_passed":passed,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}
        out["validation_result_fingerprint"]=_sha(_c(out)); return out
    @staticmethod
    def verify(result):
        x=dict(result or {}); reasons=[]; fp=str(x.get("validation_result_fingerprint") or ''); m=dict(x); m.pop("validation_result_fingerprint",None)
        if x.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("validation_result_fingerprint_missing")
        elif _sha(_c(m))!=fp: reasons.append("validation_result_fingerprint_mismatch")
        for k in ("request_fingerprint","proof_bound_stage_readiness_fingerprint","proof_bound_preflight_provenance_fingerprint","evidence_fingerprint","distinct_recurrence_proof_fingerprint","learned_recipe_fingerprint"):
            if len(str(x.get(k) or ''))!=64: reasons.append(k+"_required")
        required=tuple(x.get("required_test_ids") or []); rows=list(x.get("test_results") or [])
        if tuple(str(r.get("test_id") or '') for r in rows)!=required: reasons.append("test_result_set_mismatch")
        passed=bool(required) and all(str(r.get("status") or '')=="passed" for r in rows)
        if x.get("validation_passed") is not passed: reasons.append("validation_passed_false_claim")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority","claims_pushed","claims_merged","claims_promoted"):
            if x.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
