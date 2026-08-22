from dataclasses import dataclass,asdict
import hashlib,json
class OutcomePromotionResultError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class OutcomePromotionResultRecorder:
    @staticmethod
    def verify_packet(p):
        p=dict(p or {}); reasons=[]
        exp=str(p.get("packet_fingerprint") or ""); m=dict(p); m.pop("packet_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("packet_schema_version")
        if len(exp)!=64: reasons.append("packet_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("packet_fingerprint_mismatch")
        for k in ("review_fingerprint","request_fingerprint","result_fingerprint","outcome_preflight_provenance_fingerprint","learned_recipe_fingerprint"):
            if len(str(p.get(k) or ""))!=64: reasons.append(k+"_required")
        for k in ("execution_authority","push_authority","merge_authority","promotion_authority","claims_pushed","claims_merged","claims_promoted"):
            if p.get(k) is not False: reasons.append("packet_"+k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    def build(self,packet,*,promoter_id,expected_head_commit,observed_ref_after,operation_results,artifact_observed,release_observed,component_version):
        p=dict(packet or {}); reasons=list(self.verify_packet(p))
        if not str(promoter_id or "").strip(): reasons.append("promoter_id_required")
        if not str(component_version or ""): reasons.append("component_version_required")
        expected=str(expected_head_commit or "").strip(); observed=str(observed_ref_after or "").strip()
        if not expected: reasons.append("expected_head_commit_required")
        if not observed: reasons.append("observed_ref_after_required")
        required=tuple(p.get("required_trusted_promoter_checks") or [])
        if not required: reasons.append("required_promoter_checks_missing")
        supplied={}
        for raw in operation_results or []:
            item=dict(raw or {}); cid=str(item.get("check_id") or "").strip(); status=str(item.get("status") or "").strip()
            if not cid: reasons.append("check_id_required"); continue
            if cid in supplied: reasons.append("duplicate_check_result:"+cid); continue
            if cid not in required: reasons.append("undeclared_check_result:"+cid)
            if status not in {"passed","failed","not_run"}: reasons.append("invalid_check_status:"+cid)
            supplied[cid]={"check_id":cid,"status":status}
        for cid in required:
            if cid not in supplied: reasons.append("missing_check_result:"+cid)
        if reasons: raise OutcomePromotionResultError("|".join(dict.fromkeys(reasons)))
        ordered=[supplied[x] for x in required]
        success=(all(x["status"]=="passed" for x in ordered) and observed==expected and artifact_observed is True and release_observed is True)
        out={"schema_version":1,"component_version":str(component_version),"packet_fingerprint":p["packet_fingerprint"],
             "review_fingerprint":p["review_fingerprint"],"request_fingerprint":p["request_fingerprint"],
             "result_fingerprint":p["result_fingerprint"],"outcome_preflight_provenance_fingerprint":p["outcome_preflight_provenance_fingerprint"],
             "learned_recipe_fingerprint":p["learned_recipe_fingerprint"],"promoter_id":str(promoter_id),
             "expected_head_commit":expected,"observed_ref_after":observed,"required_promoter_checks":list(required),
             "check_results":ordered,"artifact_observed":bool(artifact_observed),"release_observed":bool(release_observed),
             "promotion_status":"succeeded" if success else "failed","claims_promoted":success,
             "merge_authority":False,"promotion_authority":False}
        out["outcome_fingerprint"]=_sha(_c(out)); return out
    @staticmethod
    def verify(o):
        o=dict(o or {}); reasons=[]
        exp=str(o.get("outcome_fingerprint") or ""); m=dict(o); m.pop("outcome_fingerprint",None)
        if len(exp)!=64: reasons.append("outcome_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("outcome_fingerprint_mismatch")
        required=tuple(o.get("required_promoter_checks") or []); results=list(o.get("check_results") or [])
        ids=tuple(str(x.get("check_id") or "") for x in results)
        if ids!=required: reasons.append("promoter_check_set_mismatch")
        statuses=tuple(str(x.get("status") or "") for x in results)
        success=(bool(required) and len(statuses)==len(required) and all(x=="passed" for x in statuses)
                 and o.get("observed_ref_after")==o.get("expected_head_commit") and o.get("artifact_observed") is True and o.get("release_observed") is True)
        if o.get("promotion_status")!=("succeeded" if success else "failed"): reasons.append("promotion_status_false_claim")
        if o.get("claims_promoted") is not success: reasons.append("claims_promoted_false_claim")
        for k in ("packet_fingerprint","review_fingerprint","request_fingerprint","result_fingerprint","outcome_preflight_provenance_fingerprint","learned_recipe_fingerprint"):
            if len(str(o.get(k) or ""))!=64: reasons.append(k+"_required")
        for k in ("merge_authority","promotion_authority"):
            if o.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
