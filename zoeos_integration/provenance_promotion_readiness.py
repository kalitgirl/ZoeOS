from __future__ import annotations
from dataclasses import dataclass,asdict
from .promotion_readiness import PromotionReadinessGate
@dataclass(frozen=True)
class ProvenancePromotionReadinessDecision:
    ready_for_reviewed_promotion:bool; reasons:tuple[str,...]; base_gate:dict; recipe_provenance_checked:bool
    recipe_provenance_fingerprint:str|None; recipe_catalog_fingerprint:str|None; recipe_fingerprint:str|None
    provenance_staging_request_fingerprint:str|None; merge_authority:bool=False; promotion_authority:bool=False
    def to_dict(self): return asdict(self)
class ProvenanceAwarePromotionReadinessGate:
    def __init__(self): self.base=PromotionReadinessGate()
    def validate(self,request,result,*,current_baseline_commit=None):
        request=dict(request or {});result=dict(result or {})
        base=self.base.validate(request,result,current_baseline_commit=current_baseline_commit);reasons=list(base.reasons)
        rb=request.get('recipe_provenance_bound') is True; sb=result.get('recipe_provenance_bound') is True
        checked=False;pf=cf=rf=sf=None
        if rb!=sb: reasons.append('request_result_provenance_bound_mismatch')
        elif rb:
            checked=True
            if request.get('provenance_stage_readiness_checked') is not True: reasons.append('request_provenance_stage_readiness_not_checked')
            if result.get('provenance_stage_readiness_checked') is not True: reasons.append('result_provenance_stage_readiness_not_checked')
            for k in ('recipe_provenance_fingerprint','recipe_catalog_fingerprint','recipe_fingerprint'):
                a=str(request.get(k) or '');b=str(result.get(k) or '')
                if len(a)!=64: reasons.append('request_'+k+'_required')
                if len(b)!=64: reasons.append('result_'+k+'_required')
                if a!=b: reasons.append('request_result_'+k+'_mismatch')
            pf=str(request.get('recipe_provenance_fingerprint') or '');cf=str(request.get('recipe_catalog_fingerprint') or '');rf=str(request.get('recipe_fingerprint') or '');sf=str(result.get('provenance_staging_request_fingerprint') or '')
            reqfp=str(request.get('request_fingerprint') or '')
            if len(sf)!=64: reasons.append('result_provenance_staging_request_fingerprint_required')
            elif sf!=reqfp: reasons.append('result_provenance_staging_request_fingerprint_mismatch')
        reasons=tuple(dict.fromkeys(reasons))
        return ProvenancePromotionReadinessDecision(not reasons,reasons,base.to_dict(),checked,pf or None,cf or None,rf or None,sf or None,False,False)
    @staticmethod
    def learning_event(decision):
        d=dict(decision.to_dict() if hasattr(decision,'to_dict') else decision or {})
        e={'event_type':'promotion_readiness','outcome':'ready' if d.get('ready_for_reviewed_promotion') else 'blocked','failed_checks':list(d.get('reasons') or []),'advisory_only':True}
        if d.get('recipe_provenance_checked') is True: e.update({'recipe_provenance_checked':True,'recipe_fingerprint':d.get('recipe_fingerprint')})
        return e
