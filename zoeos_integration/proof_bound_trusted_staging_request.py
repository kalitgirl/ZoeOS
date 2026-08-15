from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,re

class ProofBoundTrustedStagingRequestError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()

class ProofBoundTrustedStagingRequest:
    FORBIDDEN=frozenset({"execute_manifest_commands","execute_shell_from_project_data","stage_undeclared_files","skip_declared_tests","force_push","merge_without_validation","claim_success_before_tests_pass"})
    @staticmethod
    def _rel(x):
        p=Path(str(x))
        if p.is_absolute() or ".." in p.parts: raise ProofBoundTrustedStagingRequestError("staging_request_path_escape")
        s=p.as_posix()
        if not s or s==".": raise ProofBoundTrustedStagingRequestError("staging_request_path_invalid")
        return s
    @staticmethod
    def _branch(x):
        s=re.sub(r"[^a-z0-9._/-]+","-",str(x).lower()).strip("-/")
        s=re.sub(r"/+","/",s)
        if not s or s.startswith(".") or ".." in s: raise ProofBoundTrustedStagingRequestError("invalid_target_branch")
        return s[:120]
    @staticmethod
    def _evidence_reasons(e):
        e=dict(e or {}); rs=[]; fp=str(e.get("evidence_fingerprint") or ""); m=dict(e); m.pop("evidence_fingerprint",None)
        if e.get("schema_version")!=1: rs.append("evidence_schema_version")
        if e.get("proof_bound_preflight_provenance_bound") is not True: rs.append("proof_bound_preflight_provenance_bound_required")
        if len(fp)!=64: rs.append("evidence_fingerprint_missing")
        elif _sha(_c(m))!=fp: rs.append("evidence_fingerprint_mismatch")
        for k in ("proof_bound_preflight_provenance_fingerprint","distinct_recurrence_proof_fingerprint","distinct_recurrence_provenance_fingerprint","learned_recipe_fingerprint","sealed_recipe_fingerprint","catalog_fingerprint","snapshot_fingerprint","plan_fingerprint"):
            if len(str(e.get(k) or ""))!=64: rs.append(k+"_required")
        if int(e.get("distinct_recurrence_unique_outcome_count") or 0)<2: rs.append("minimum_distinct_recurrence_required")
        if e.get("preflight_ready_to_stage") is not True: rs.append("preflight_ready_to_stage_required")
        for k in ("execution_authority","claims_executed","claims_promoted"):
            if e.get(k) is not False: rs.append(k+"_must_be_false")
        return tuple(dict.fromkeys(rs))
    def build(self,decision,evidence,*,target_branch,component_version):
        d=dict(decision.to_dict() if hasattr(decision,"to_dict") else decision or {}); e=dict(evidence or {}); rs=list(self._evidence_reasons(e))
        if d.get("ready_for_trusted_staging") is not True: rs.append("stage_readiness_not_passed")
        if d.get("reasons"): rs.append("stage_readiness_has_reasons")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if d.get(k) is not False: rs.append("stage_readiness_"+k+"_must_be_false")
        for k in ("evidence_fingerprint","proof_bound_preflight_provenance_fingerprint","distinct_recurrence_proof_fingerprint","distinct_recurrence_provenance_fingerprint","learned_recipe_fingerprint","baseline_commit"):
            if str(d.get(k) or "")!=str(e.get(k) or ""): rs.append("decision_"+k+"_mismatch")
        n=int(e.get("distinct_recurrence_unique_outcome_count") or 0)
        if int(d.get("distinct_recurrence_unique_outcome_count") or 0)!=n: rs.append("decision_unique_outcome_count_mismatch")
        files=tuple(sorted(dict.fromkeys(self._rel(x) for x in (e.get("touched_files") or []))))
        tests=tuple(sorted(dict.fromkeys(str(x).strip() for x in (e.get("required_tests") or []) if str(x).strip())))
        if not files: rs.append("touched_files_required")
        if not tests: rs.append("required_tests_required")
        if tuple(d.get("touched_files") or ())!=files: rs.append("decision_touched_files_mismatch")
        if tuple(d.get("required_tests") or ())!=tests: rs.append("decision_required_tests_mismatch")
        if not str(component_version or "").strip(): rs.append("component_version_required")
        branch=self._branch(target_branch); rs=tuple(dict.fromkeys(rs))
        if rs: raise ProofBoundTrustedStagingRequestError("|".join(rs))
        ready={k:d[k] for k in ("evidence_fingerprint","proof_bound_preflight_provenance_fingerprint","distinct_recurrence_proof_fingerprint","distinct_recurrence_provenance_fingerprint","learned_recipe_fingerprint","baseline_commit")}
        ready.update({"ready_for_trusted_staging":True,"distinct_recurrence_unique_outcome_count":n,"touched_files":list(files),"required_tests":list(tests),"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False})
        r={"schema_version":1,"component_version":str(component_version),"baseline_commit":e["baseline_commit"],"target_branch":branch,
           "proof_bound_stage_readiness_checked":True,"proof_bound_stage_readiness_fingerprint":_sha(_c(ready)),
           "evidence_fingerprint":e["evidence_fingerprint"],"proof_bound_preflight_provenance_bound":True,
           "proof_bound_preflight_provenance_fingerprint":e["proof_bound_preflight_provenance_fingerprint"],
           "distinct_recurrence_proof_fingerprint":e["distinct_recurrence_proof_fingerprint"],
           "distinct_recurrence_provenance_fingerprint":e["distinct_recurrence_provenance_fingerprint"],
           "distinct_recurrence_unique_outcome_count":n,"learned_recipe_fingerprint":e["learned_recipe_fingerprint"],
           "sealed_recipe_proposal_id":str(e.get("sealed_recipe_proposal_id") or ""),"sealed_recipe_fingerprint":e["sealed_recipe_fingerprint"],
           "catalog_fingerprint":e["catalog_fingerprint"],"snapshot_fingerprint":e["snapshot_fingerprint"],"plan_fingerprint":e["plan_fingerprint"],
           "touched_files":list(files),"required_test_ids":list(tests),
           "allowed_operations":["verify_exact_baseline","verify_exact_snapshot","stage_declared_files_only","run_registered_test_ids_only","produce_validation_result"],
           "forbidden_operations":sorted(self.FORBIDDEN),"execution_authority":False,"staging_authority":False,"push_authority":False,
           "merge_authority":False,"promotion_authority":False,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}
        r["request_fingerprint"]=_sha(_c(r)); return r
    @staticmethod
    def verify(r):
        r=dict(r or {}); rs=[]; fp=str(r.get("request_fingerprint") or ""); m=dict(r); m.pop("request_fingerprint",None)
        if r.get("schema_version")!=1: rs.append("schema_version")
        if len(fp)!=64: rs.append("request_fingerprint_missing")
        elif _sha(_c(m))!=fp: rs.append("request_fingerprint_mismatch")
        if r.get("proof_bound_stage_readiness_checked") is not True: rs.append("proof_bound_stage_readiness_checked_required")
        if len(str(r.get("proof_bound_stage_readiness_fingerprint") or ""))!=64: rs.append("proof_bound_stage_readiness_fingerprint_required")
        if r.get("proof_bound_preflight_provenance_bound") is not True: rs.append("proof_bound_preflight_provenance_bound_required")
        for k in ("evidence_fingerprint","proof_bound_preflight_provenance_fingerprint","distinct_recurrence_proof_fingerprint","distinct_recurrence_provenance_fingerprint","learned_recipe_fingerprint","sealed_recipe_fingerprint","catalog_fingerprint","snapshot_fingerprint","plan_fingerprint"):
            if len(str(r.get(k) or ""))!=64: rs.append(k+"_required")
        if int(r.get("distinct_recurrence_unique_outcome_count") or 0)<2: rs.append("minimum_distinct_recurrence_required")
        if not ProofBoundTrustedStagingRequest.FORBIDDEN.issubset(set(r.get("forbidden_operations") or [])): rs.append("forbidden_operations_incomplete")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority","claims_staged","claims_pushed","claims_merged","claims_promoted"):
            if r.get(k) is not False: rs.append(k+"_must_be_false")
        return Verification(not rs,tuple(dict.fromkeys(rs)))
