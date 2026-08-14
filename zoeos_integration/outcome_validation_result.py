from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json

class OutcomeValidationResultError(ValueError): pass

@dataclass(frozen=True)
class OutcomeValidationResultVerification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()

def _sha(v): return hashlib.sha256(v).hexdigest()

class OutcomeValidationResultRecorder:
    """Seal factual test outcomes for a v0.72 outcome-provenance staging request.

    The recorder does not run tests. It records only supplied results for the
    request's declared test IDs and preserves the exact outcome-preflight
    provenance and learned lineage without granting execution or promotion authority.
    """

    @staticmethod
    def verify_request(request):
        r=dict(request or {}); reasons=[]
        expected=str(r.get('request_fingerprint') or '')
        material=dict(r); material.pop('request_fingerprint',None)
        if r.get('schema_version')!=1: reasons.append('request_schema_version')
        if len(expected)!=64: reasons.append('request_fingerprint_missing')
        elif _sha(_c(material))!=expected: reasons.append('request_fingerprint_mismatch')
        if r.get('outcome_preflight_provenance_bound') is not True:
            reasons.append('outcome_preflight_provenance_bound_required')
        if r.get('outcome_stage_readiness_checked') is not True:
            reasons.append('outcome_stage_readiness_checked_required')
        for key in (
            'outcome_preflight_provenance_fingerprint','learned_recipe_fingerprint',
            'catalog_fingerprint','sealed_recipe_fingerprint','snapshot_fingerprint','plan_fingerprint'
        ):
            if len(str(r.get(key) or ''))!=64: reasons.append(key+'_required')
        if not str(r.get('original_learned_proposal_id') or ''):
            reasons.append('original_learned_proposal_id_required')
        if not str(r.get('learned_failure_key') or ''):
            reasons.append('learned_failure_key_required')
        for key in ('execution_authority','push_authority','merge_authority','promotion_authority'):
            if r.get(key) is not False: reasons.append('request_'+key+'_must_be_false')
        return tuple(dict.fromkeys(reasons))

    def build(self,request,test_results,*,runner_id,component_version):
        r=dict(request or {}); reasons=list(self.verify_request(r))
        runner=str(runner_id or '').strip()
        if not runner: reasons.append('runner_id_required')
        if not str(component_version or ''): reasons.append('component_version_required')
        required=tuple(sorted(dict.fromkeys(str(x) for x in (r.get('required_test_ids') or []))))
        if not required: reasons.append('required_test_ids_missing')
        supplied={}
        for raw in test_results or []:
            item=dict(raw or {}); tid=str(item.get('test_id') or '').strip(); status=str(item.get('status') or '').strip()
            if not tid:
                reasons.append('test_id_required'); continue
            if tid in supplied:
                reasons.append('duplicate_test_result:'+tid); continue
            if tid not in required: reasons.append('undeclared_test_result:'+tid)
            if status not in {'passed','failed'}: reasons.append('invalid_test_status:'+tid)
            supplied[tid]={'test_id':tid,'status':status}
        for tid in required:
            if tid not in supplied: reasons.append('missing_test_result:'+tid)
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise OutcomeValidationResultError('|'.join(reasons))
        results=[supplied[tid] for tid in required]
        passed=all(x['status']=='passed' for x in results)
        out={
            'schema_version':1,'component_version':str(component_version),
            'request_fingerprint':r['request_fingerprint'],'baseline_commit':r.get('baseline_commit'),
            'target_branch':r.get('target_branch'),'proposal_id':r.get('proposal_id'),
            'snapshot_fingerprint':r.get('snapshot_fingerprint'),'plan_fingerprint':r.get('plan_fingerprint'),
            'runner_id':runner,'required_test_ids':list(required),'test_results':results,
            'validation_status':'passed' if passed else 'failed','all_required_tests_reported':True,
            'outcome_preflight_provenance_bound':True,
            'outcome_preflight_provenance_fingerprint':r['outcome_preflight_provenance_fingerprint'],
            'original_learned_proposal_id':r.get('original_learned_proposal_id'),
            'learned_recipe_fingerprint':r.get('learned_recipe_fingerprint'),
            'learned_failure_key':r.get('learned_failure_key'),
            'catalog_fingerprint':r.get('catalog_fingerprint'),'sealed_recipe_fingerprint':r.get('sealed_recipe_fingerprint'),
            'outcome_stage_readiness_checked':True,
            'claims_staged':False,'claims_pushed':False,'claims_merged':False,'claims_promoted':False,
            'merge_authority':False,'promotion_authority':False,
        }
        out['result_fingerprint']=_sha(_c(out)); return out

    @staticmethod
    def verify(result):
        r=dict(result or {}); reasons=[]
        expected=str(r.get('result_fingerprint') or '')
        material=dict(r); material.pop('result_fingerprint',None)
        if r.get('schema_version')!=1: reasons.append('schema_version')
        if len(expected)!=64: reasons.append('result_fingerprint_missing')
        elif _sha(_c(material))!=expected: reasons.append('result_fingerprint_mismatch')
        required=tuple(r.get('required_test_ids') or []); results=list(r.get('test_results') or [])
        ids=tuple(str(x.get('test_id') or '') for x in results)
        if ids!=required: reasons.append('test_result_set_mismatch')
        statuses=tuple(str(x.get('status') or '') for x in results)
        should_pass=bool(required) and len(statuses)==len(required) and all(x=='passed' for x in statuses)
        if r.get('validation_status')!=('passed' if should_pass else 'failed'):
            reasons.append('validation_status_false_claim')
        if r.get('all_required_tests_reported') is not True:
            reasons.append('all_required_tests_reported_must_be_true')
        if r.get('outcome_preflight_provenance_bound') is not True:
            reasons.append('outcome_preflight_provenance_bound_required')
        if r.get('outcome_stage_readiness_checked') is not True:
            reasons.append('outcome_stage_readiness_checked_required')
        for key in (
            'outcome_preflight_provenance_fingerprint','learned_recipe_fingerprint',
            'catalog_fingerprint','sealed_recipe_fingerprint','snapshot_fingerprint','plan_fingerprint'
        ):
            if len(str(r.get(key) or ''))!=64: reasons.append(key+'_required')
        for key in ('claims_staged','claims_pushed','claims_merged','claims_promoted','merge_authority','promotion_authority'):
            if r.get(key) is not False: reasons.append(key+'_must_be_false')
        return OutcomeValidationResultVerification(not reasons,tuple(dict.fromkeys(reasons)))

    @staticmethod
    def learning_event(result):
        verification=OutcomeValidationResultRecorder.verify(result)
        if not verification.ok: raise OutcomeValidationResultError('unverified_result_for_learning')
        failed=[x['test_id'] for x in result.get('test_results') or [] if x.get('status')=='failed']
        return {
            'event_type':'outcome_validation_result','outcome':result.get('validation_status'),
            'failed_checks':failed,
            'outcome_preflight_provenance_fingerprint':result.get('outcome_preflight_provenance_fingerprint'),
            'learned_recipe_fingerprint':result.get('learned_recipe_fingerprint'),
            'result_fingerprint':result.get('result_fingerprint'),'advisory_only':True,
        }
