from dataclasses import dataclass,asdict
import hashlib,json
from .validation_result import SealedValidationResult
from .provenance_staging_request import ProvenanceAwareTrustedStagingRequest
class ProvenanceValidationResultError(ValueError): pass
@dataclass(frozen=True)
class ProvenanceValidationResultVerification:
    ok:bool; reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _h(v): return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":")).encode()).hexdigest()
class ProvenanceAwareSealedValidationResult:
    def __init__(self): self.base=SealedValidationResult()
    def build(self,request,test_results,*,runner_id):
        request=dict(request or {}); check=ProvenanceAwareTrustedStagingRequest.verify(request)
        if not check.ok: raise ProvenanceValidationResultError('provenance_staging_request_invalid:'+','.join(check.reasons))
        result=self.base.build(request,test_results,runner_id=runner_id)
        if request.get('recipe_provenance_bound') is not True: return result
        lineage={}
        for k in ('recipe_provenance_fingerprint','recipe_catalog_fingerprint','recipe_fingerprint'):
            v=str(request.get(k) or '')
            if len(v)!=64: raise ProvenanceValidationResultError(k+'_required')
            lineage[k]=v
        if request.get('provenance_stage_readiness_checked') is not True: raise ProvenanceValidationResultError('provenance_stage_readiness_checked_required')
        result.pop('result_fingerprint',None); result.update({'recipe_provenance_bound':True,**lineage,'provenance_stage_readiness_checked':True,'provenance_staging_request_fingerprint':request['request_fingerprint']}); result['result_fingerprint']=_h(result); return result
    @staticmethod
    def verify(result):
        result=dict(result or {}); base=SealedValidationResult.verify(result); reasons=list(base.reasons)
        if result.get('recipe_provenance_bound') is True:
            if result.get('provenance_stage_readiness_checked') is not True: reasons.append('provenance_stage_readiness_checked_required')
            if len(str(result.get('provenance_staging_request_fingerprint') or ''))!=64: reasons.append('provenance_staging_request_fingerprint_required')
            for k in ('recipe_provenance_fingerprint','recipe_catalog_fingerprint','recipe_fingerprint'):
                if len(str(result.get(k) or ''))!=64: reasons.append(k+'_required')
        elif result.get('provenance_stage_readiness_checked') is True: reasons.append('false_provenance_stage_readiness_claim')
        reasons=tuple(dict.fromkeys(reasons)); return ProvenanceValidationResultVerification(not reasons,reasons)
    @staticmethod
    def learning_event(result):
        v=ProvenanceAwareSealedValidationResult.verify(result)
        if not v.ok: raise ProvenanceValidationResultError('unverified_result_for_learning')
        failed=[x['test_id'] for x in result.get('test_results') or [] if x.get('status')=='failed']
        event={'event_type':'trusted_validation_result','outcome':result.get('validation_status'),'failed_checks':failed,'request_fingerprint':result.get('request_fingerprint'),'result_fingerprint':result.get('result_fingerprint'),'advisory_only':True}
        if result.get('recipe_provenance_bound') is True: event.update({'recipe_provenance_bound':True,'recipe_fingerprint':result.get('recipe_fingerprint')})
        return event
