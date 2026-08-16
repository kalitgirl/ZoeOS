from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
from .staging_request import TrustedStagingRequest

class OutcomeTrustedStagingRequestError(ValueError): pass
@dataclass(frozen=True)
class OutcomeTrustedStagingRequestVerification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()

class OutcomeTrustedStagingRequest:
    """Adapt a passing v0.71 outcome-aware readiness decision to the existing trusted staging request without inventing missing snapshot state."""
    def __init__(self,*,trusted_test_ids=()): self.base=TrustedStagingRequest(trusted_test_ids=trusted_test_ids)
    def build(self,readiness_decision,evidence,*,target_branch,component_version):
        d=dict(readiness_decision.to_dict() if hasattr(readiness_decision,'to_dict') else readiness_decision or {})
        e=dict(evidence or {}); reasons=[]
        if d.get('ready_for_trusted_staging') is not True: reasons.append('outcome_stage_readiness_not_passed')
        if d.get('execution_authority') is not False: reasons.append('outcome_stage_execution_authority_forbidden')
        efp=str(e.get('evidence_fingerprint') or '')
        if d.get('evidence_fingerprint')!=efp: reasons.append('outcome_evidence_fingerprint_mismatch')
        pfp=str(e.get('outcome_preflight_provenance_fingerprint') or '')
        if len(pfp)!=64: reasons.append('outcome_preflight_provenance_fingerprint_required')
        if d.get('outcome_preflight_provenance_fingerprint')!=pfp: reasons.append('outcome_preflight_provenance_fingerprint_mismatch')
        if e.get('outcome_preflight_provenance_bound') is not True: reasons.append('outcome_preflight_provenance_bound_required')
        baseline=str(e.get('baseline_commit') or '')
        if d.get('baseline_commit')!=baseline: reasons.append('outcome_baseline_commit_mismatch')
        df=tuple(sorted(str(x) for x in (d.get('touched_files') or []))); ef=tuple(sorted(str(x) for x in (e.get('touched_files') or [])))
        if df!=ef: reasons.append('outcome_touched_files_mismatch')
        dt=tuple(sorted(str(x) for x in (d.get('required_tests') or []))); et=tuple(sorted(str(x) for x in (e.get('required_tests') or [])))
        if dt!=et: reasons.append('outcome_required_tests_mismatch')
        sfp=str(e.get('snapshot_fingerprint') or '')
        if len(sfp)!=64: reasons.append('snapshot_fingerprint_required')
        for k in ('learned_recipe_fingerprint','catalog_fingerprint','sealed_recipe_fingerprint','plan_fingerprint'):
            if len(str(e.get(k) or ''))!=64: reasons.append(k+'_required')
        if not str(e.get('original_learned_proposal_id') or ''): reasons.append('original_learned_proposal_id_required')
        if not str(e.get('learned_failure_key') or ''): reasons.append('learned_failure_key_required')
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise OutcomeTrustedStagingRequestError('|'.join(reasons))
        adapted={'ready_for_trusted_staging':True,'reasons':[],'evidence_fingerprint':efp,'baseline_commit':baseline,'snapshot_fingerprint':sfp,'touched_files':df,'required_tests':dt,'execution_authority':False}
        r=self.base.build(adapted,e,target_branch=target_branch,component_version=component_version)
        r.pop('request_fingerprint',None)
        r.update({'outcome_preflight_provenance_bound':True,'outcome_preflight_provenance_fingerprint':pfp,'original_learned_proposal_id':str(e.get('original_learned_proposal_id') or ''),'learned_recipe_fingerprint':str(e.get('learned_recipe_fingerprint') or ''),'learned_failure_key':str(e.get('learned_failure_key') or ''),'catalog_fingerprint':str(e.get('catalog_fingerprint') or ''),'sealed_recipe_fingerprint':str(e.get('sealed_recipe_fingerprint') or ''),'outcome_stage_readiness_checked':True})
        r['request_fingerprint']=_sha(_c(r)); return r
    @staticmethod
    def verify(r):
        r=dict(r or {}); reasons=list(TrustedStagingRequest.verify(r).reasons)
        if r.get('outcome_preflight_provenance_bound') is not True: reasons.append('outcome_preflight_provenance_bound_required')
        if r.get('outcome_stage_readiness_checked') is not True: reasons.append('outcome_stage_readiness_checked_required')
        for k in ('outcome_preflight_provenance_fingerprint','learned_recipe_fingerprint','catalog_fingerprint','sealed_recipe_fingerprint'):
            if len(str(r.get(k) or ''))!=64: reasons.append(k+'_required')
        if not str(r.get('original_learned_proposal_id') or ''): reasons.append('original_learned_proposal_id_required')
        if not str(r.get('learned_failure_key') or ''): reasons.append('learned_failure_key_required')
        return OutcomeTrustedStagingRequestVerification(not reasons,tuple(dict.fromkeys(reasons)))
