from dataclasses import dataclass,asdict
import hashlib,json,re
class OutcomePromotionPacketError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class OutcomePromotionPacket:
    @staticmethod
    def verify_review(r):
        r=dict(r or {}); reasons=[]; exp=str(r.get("review_fingerprint") or ""); m=dict(r); m.pop("review_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("review_schema_version")
        if r.get("review_decision")!="approved": reasons.append("approved_review_required")
        if r.get("ready_for_reviewed_promotion") is not True: reasons.append("review_readiness_required")
        if r.get("readiness_reasons"): reasons.append("review_readiness_reasons_must_be_empty")
        if len(exp)!=64: reasons.append("review_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("review_fingerprint_mismatch")
        if r.get("outcome_preflight_provenance_bound") is not True: reasons.append("outcome_preflight_provenance_bound_required")
        for k in ("request_fingerprint","result_fingerprint","outcome_preflight_provenance_fingerprint","learned_recipe_fingerprint"):
            if len(str(r.get(k) or ""))!=64: reasons.append(k+"_required")
        for k in ("claims_pushed","claims_merged","claims_promoted","push_authority","merge_authority","promotion_authority"):
            if r.get(k) is not False: reasons.append("review_"+k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    def build(self,review,*,baseline_commit,target_version,component_version):
        r=dict(review or {}); reasons=list(self.verify_review(r))
        if not str(baseline_commit or "").strip(): reasons.append("baseline_commit_required")
        if not re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?",str(target_version or "")): reasons.append("invalid_target_version")
        if not str(component_version or ""): reasons.append("component_version_required")
        if reasons: raise OutcomePromotionPacketError("|".join(dict.fromkeys(reasons)))
        out={"schema_version":1,"component_version":str(component_version),"target_version":str(target_version),
        "baseline_commit":str(baseline_commit),"review_fingerprint":r["review_fingerprint"],"request_fingerprint":r["request_fingerprint"],
        "result_fingerprint":r["result_fingerprint"],"outcome_preflight_provenance_bound":True,
        "outcome_preflight_provenance_fingerprint":r["outcome_preflight_provenance_fingerprint"],"learned_recipe_fingerprint":r["learned_recipe_fingerprint"],
        "required_trusted_promoter_checks":["baseline_still_matches","review_fingerprint_still_verifies","request_result_lineage_still_matches","outcome_preflight_provenance_still_matches","all_required_tests_remain_passed","no_undeclared_files_in_promotion_diff"],
        "execution_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,
        "claims_pushed":False,"claims_merged":False,"claims_promoted":False}
        out["packet_fingerprint"]=_sha(_c(out)); return out
    @staticmethod
    def verify(p):
        p=dict(p or {}); reasons=[]; exp=str(p.get("packet_fingerprint") or ""); m=dict(p); m.pop("packet_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("schema_version")
        if len(exp)!=64: reasons.append("packet_fingerprint_missing")
        elif _sha(_c(m))!=exp: reasons.append("packet_fingerprint_mismatch")
        for k in ("review_fingerprint","request_fingerprint","result_fingerprint","outcome_preflight_provenance_fingerprint","learned_recipe_fingerprint"):
            if len(str(p.get(k) or ""))!=64: reasons.append(k+"_required")
        for k in ("execution_authority","push_authority","merge_authority","promotion_authority","claims_pushed","claims_merged","claims_promoted"):
            if p.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
