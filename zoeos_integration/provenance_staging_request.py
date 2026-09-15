from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
from .staging_request import TrustedStagingRequest
class ProvenanceStagingRequestError(ValueError): pass
@dataclass(frozen=True)
class ProvenanceStagingRequestVerification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
def _sha(v): return hashlib.sha256(v).hexdigest()
class ProvenanceAwareTrustedStagingRequest:
    """Carry verified recipe lineage from v0.46 into the trusted-staging request."""
    def __init__(self,*,trusted_test_ids=()): self.base=TrustedStagingRequest(trusted_test_ids=trusted_test_ids)
    def build(self,readiness_decision,evidence,*,target_branch,component_version):
        decision=dict(readiness_decision or {}); evidence=dict(evidence or {})
        if decision.get("ready_for_trusted_staging") is not True: raise ProvenanceStagingRequestError("stage_readiness_not_passed")
        if decision.get("execution_authority") is not False: raise ProvenanceStagingRequestError("stage_gate_execution_authority_forbidden")
        base_gate=dict(decision.get("base_gate") or {})
        if base_gate.get("ready_for_trusted_staging") is not True: raise ProvenanceStagingRequestError("base_stage_readiness_not_passed")
        request=self.base.build(base_gate,evidence,target_branch=target_branch,component_version=component_version)
        if evidence.get("recipe_provenance_bound") is not True:
            if decision.get("recipe_provenance_checked") not in (False,None): raise ProvenanceStagingRequestError("unexpected_recipe_provenance_check_for_unbound_evidence")
            return request
        reasons=[]
        if decision.get("recipe_provenance_checked") is not True: reasons.append("recipe_provenance_not_checked")
        pairs=(("recipe_provenance_fingerprint","recipe_provenance_fingerprint"),("catalog_fingerprint","recipe_catalog_fingerprint"),("recipe_fingerprint","recipe_fingerprint")); lineage={}
        for dk,ek in pairs:
            observed=str(decision.get(dk) or ""); expected=str(evidence.get(ek) or "")
            if len(observed)!=64: reasons.append(dk+"_required")
            if observed!=expected: reasons.append(dk+"_mismatch")
            lineage[ek]=expected
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise ProvenanceStagingRequestError("|".join(reasons))
        request.pop("request_fingerprint",None)
        request.update({"recipe_provenance_bound":True,**lineage,"provenance_stage_readiness_checked":True})
        request["request_fingerprint"]=_sha(_canonical(request)); return request
    @staticmethod
    def verify(request):
        request=dict(request or {}); base=TrustedStagingRequest.verify(request); reasons=list(base.reasons)
        if request.get("recipe_provenance_bound") is True:
            if request.get("provenance_stage_readiness_checked") is not True: reasons.append("provenance_stage_readiness_checked_required")
            for key in ("recipe_provenance_fingerprint","recipe_catalog_fingerprint","recipe_fingerprint"):
                if len(str(request.get(key) or ""))!=64: reasons.append(key+"_required")
        elif request.get("provenance_stage_readiness_checked") is True: reasons.append("false_provenance_stage_readiness_claim")
        reasons=tuple(dict.fromkeys(reasons)); return ProvenanceStagingRequestVerification(not reasons,reasons)
