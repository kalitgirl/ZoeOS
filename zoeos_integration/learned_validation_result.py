from dataclasses import dataclass,asdict
import hashlib,json
class LearnedValidationResultError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool; reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class LearnedValidationResultRecorder:
    @staticmethod
    def verify_request(r):
        r=dict(r or {}); reasons=[]; exp=str(r.get("request_fingerprint") or ""); m=dict(r); m.pop("request_fingerprint",None)
        if len(exp)!=64: reasons.append("request_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("request_fingerprint_mismatch")
        if r.get("learned_preflight_provenance_bound") is not True: reasons.append("learned_preflight_provenance_bound_required")
        if r.get("learned_stage_readiness_checked") is not True: reasons.append("learned_stage_readiness_checked_required")
        for k in ("learned_preflight_provenance_fingerprint","learned_recipe_fingerprint","catalog_fingerprint","sealed_recipe_fingerprint"):
            if len(str(r.get(k) or ""))!=64: reasons.append(k+"_required")
        for k in ("execution_authority","push_authority","merge_authority","promotion_authority"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    def build(self,r,test_results,*,runner_id,component_version):
        r=dict(r or {}); reasons=list(self.verify_request(r)); required=tuple(sorted(set(map(str,r.get("required_test_ids") or []))))
        if not required: reasons.append("required_test_ids_missing")
        if not runner_id: reasons.append("runner_id_required")
        supplied={}
        for raw in test_results or []:
            item=dict(raw); tid=str(item.get("test_id") or ""); status=str(item.get("status") or "")
            if tid in supplied: reasons.append("duplicate_test_result:"+tid); continue
            if tid not in required: reasons.append("undeclared_test_result:"+tid)
            if status not in {"passed","failed"}: reasons.append("invalid_test_status:"+tid)
            supplied[tid]={"test_id":tid,"status":status}
        for tid in required:
            if tid not in supplied: reasons.append("missing_test_result:"+tid)
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise LearnedValidationResultError("|".join(reasons))
        results=[supplied[x] for x in required]; passed=all(x["status"]=="passed" for x in results)
        out={"schema_version":1,"component_version":str(component_version),"request_fingerprint":r["request_fingerprint"],"baseline_commit":r.get("baseline_commit"),"target_branch":r.get("target_branch"),"proposal_id":r.get("proposal_id"),"snapshot_fingerprint":r.get("snapshot_fingerprint"),"plan_fingerprint":r.get("plan_fingerprint"),"runner_id":str(runner_id),"required_test_ids":list(required),"test_results":results,"validation_status":"passed" if passed else "failed","all_required_tests_reported":True,"learned_preflight_provenance_bound":True,"learned_preflight_provenance_fingerprint":r["learned_preflight_provenance_fingerprint"],"original_learned_proposal_id":r.get("original_learned_proposal_id"),"learned_recipe_fingerprint":r.get("learned_recipe_fingerprint"),"learned_failure_key":r.get("learned_failure_key"),"catalog_fingerprint":r.get("catalog_fingerprint"),"sealed_recipe_fingerprint":r.get("sealed_recipe_fingerprint"),"learned_stage_readiness_checked":True,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False,"merge_authority":False,"promotion_authority":False}
        out["result_fingerprint"]=_sha(_c(out)); return out
    @staticmethod
    def verify(r):
        r=dict(r or {}); reasons=[]; exp=str(r.get("result_fingerprint") or ""); m=dict(r); m.pop("result_fingerprint",None)
        if len(exp)!=64: reasons.append("result_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("result_fingerprint_mismatch")
        req=tuple(r.get("required_test_ids") or []); results=list(r.get("test_results") or []); ids=tuple(str(x.get("test_id") or "") for x in results)
        if ids!=req: reasons.append("test_result_set_mismatch")
        statuses=tuple(str(x.get("status") or "") for x in results); should=bool(req) and len(statuses)==len(req) and all(x=="passed" for x in statuses)
        if r.get("validation_status")!=("passed" if should else "failed"): reasons.append("validation_status_false_claim")
        for k in ("claims_staged","claims_pushed","claims_merged","claims_promoted","merge_authority","promotion_authority"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
