from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib,json,re
SCHEMA_VERSION=1
ALLOWED_OPERATION_STATUSES=frozenset({"passed","failed","not_run"})
class PromotionOutcomeError(ValueError): pass
@dataclass(frozen=True)
class PromotionOutcomeVerification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha256(v): return hashlib.sha256(v).hexdigest()

class SealedPromotionOutcome:
    @staticmethod
    def _verify_packet(packet):
        packet=dict(packet or {}); reasons=[]
        expected=packet.get("packet_fingerprint"); material=dict(packet); material.pop("packet_fingerprint",None)
        if packet.get("schema_version")!=1: reasons.append("packet_schema_version")
        if not isinstance(expected,str) or len(expected)!=64: reasons.append("packet_fingerprint_missing")
        elif _sha256(_canonical(material))!=expected: reasons.append("packet_fingerprint_mismatch")
        if packet.get("approved_for_trusted_promotion_review") is not True: reasons.append("packet_approval_flag_required")
        required={"baseline_still_matches","review_fingerprint_still_verifies","validation_result_still_matches_review","all_required_tests_remain_passed","no_undeclared_files_in_promotion_diff"}
        if not required.issubset(set(packet.get("required_trusted_promoter_checks") or [])): reasons.append("packet_promoter_checks_incomplete")
        for key in ("execution_authority","push_authority","merge_authority","promotion_authority","claims_pushed","claims_merged","claims_promoted"):
            if packet.get(key) is not False: reasons.append("packet_"+key+"_must_be_false")
        return tuple(reasons)
    @staticmethod
    def _safe_sha(value,field):
        text=str(value or "").strip()
        if not re.fullmatch(r"[0-9a-fA-F]{40,64}",text): raise PromotionOutcomeError(field+"_invalid")
        return text.lower()
    @staticmethod
    def _safe_artifact_name(value):
        name=str(value or "").strip()
        if not name or "/" in name or "\\" in name or name in {".",".."} or len(name)>180: raise PromotionOutcomeError("artifact_name_invalid")
        return name
    @staticmethod
    def _safe_sha256(value,field):
        text=str(value or "").strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}",text): raise PromotionOutcomeError(field+"_invalid")
        return text
    def build(self,packet,*,promoter_id,observed_baseline_before,expected_head_commit,observed_ref_after,operation_results,artifact_name,artifact_sha256,artifact_observed,release_observed):
        packet=dict(packet or {}); reasons=list(self._verify_packet(packet))
        if not str(promoter_id or "").strip(): reasons.append("promoter_id_required")
        baseline=self._safe_sha(packet.get("baseline_commit"),"packet_baseline")
        before=self._safe_sha(observed_baseline_before,"observed_baseline_before")
        head=self._safe_sha(expected_head_commit,"expected_head_commit")
        after=self._safe_sha(observed_ref_after,"observed_ref_after")
        if before!=baseline: reasons.append("baseline_changed_before_promotion")
        required=tuple(sorted(dict.fromkeys(packet.get("required_trusted_promoter_checks") or [])))
        supplied={}
        for raw in operation_results or []:
            item=dict(raw or {}); check_id=str(item.get("check_id") or "").strip(); status=str(item.get("status") or "").strip()
            if not check_id: reasons.append("check_id_required"); continue
            if check_id in supplied: reasons.append("duplicate_check_result:"+check_id); continue
            if check_id not in required: reasons.append("undeclared_check_result:"+check_id)
            if status not in ALLOWED_OPERATION_STATUSES: reasons.append("invalid_check_status:"+check_id)
            supplied[check_id]={"check_id":check_id,"status":status}
        for check_id in required:
            if check_id not in supplied: reasons.append("missing_check_result:"+check_id)
        normalized=[supplied[x] for x in required if x in supplied]
        name=self._safe_artifact_name(artifact_name); artifact_hash=self._safe_sha256(artifact_sha256,"artifact_sha256")
        checks_passed=len(normalized)==len(required) and all(x["status"]=="passed" for x in normalized)
        promoted=checks_passed and after==head and bool(artifact_observed) and bool(release_observed)
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise PromotionOutcomeError("|".join(reasons))
        outcome={
          "schema_version":SCHEMA_VERSION,"component_version":"0.37.0","packet_fingerprint":packet["packet_fingerprint"],
          "target_version":packet.get("target_version"),"target_branch":packet.get("target_branch"),"baseline_commit":baseline,
          "promoter_id":str(promoter_id).strip(),"observed_baseline_before":before,"expected_head_commit":head,"observed_ref_after":after,
          "required_promoter_checks":list(required),"check_results":normalized,"artifact_name":name,"artifact_sha256":artifact_hash,
          "artifact_observed":bool(artifact_observed),"release_observed":bool(release_observed),
          "promotion_status":"succeeded" if promoted else "failed","claims_promoted":promoted,"learning_advisory_only":True}
        outcome["outcome_fingerprint"]=_sha256(_canonical(outcome)); return outcome
    @staticmethod
    def verify(outcome):
        outcome=dict(outcome or {}); reasons=[]
        expected=outcome.get("outcome_fingerprint"); material=dict(outcome); material.pop("outcome_fingerprint",None)
        if outcome.get("schema_version")!=SCHEMA_VERSION: reasons.append("schema_version")
        if not isinstance(expected,str) or len(expected)!=64: reasons.append("outcome_fingerprint_missing")
        elif _sha256(_canonical(material))!=expected: reasons.append("outcome_fingerprint_mismatch")
        required=tuple(outcome.get("required_promoter_checks") or []); results=list(outcome.get("check_results") or [])
        ids=[str(x.get("check_id") or "") for x in results]
        if tuple(ids)!=required: reasons.append("check_result_set_mismatch")
        if len(ids)!=len(set(ids)): reasons.append("duplicate_check_ids")
        statuses=[str(x.get("status") or "") for x in results]
        if any(s not in ALLOWED_OPERATION_STATUSES for s in statuses): reasons.append("invalid_check_status")
        success=bool(required) and len(statuses)==len(required) and all(s=="passed" for s in statuses) and outcome.get("observed_ref_after")==outcome.get("expected_head_commit") and outcome.get("artifact_observed") is True and outcome.get("release_observed") is True
        if outcome.get("promotion_status")!=("succeeded" if success else "failed"): reasons.append("promotion_status_false_claim")
        if outcome.get("claims_promoted") is not success: reasons.append("claims_promoted_false_claim")
        if outcome.get("learning_advisory_only") is not True: reasons.append("learning_advisory_only_required")
        return PromotionOutcomeVerification(not reasons,tuple(reasons))
    @staticmethod
    def write(outcome,path):
        v=SealedPromotionOutcome.verify(outcome)
        if not v.ok: raise PromotionOutcomeError("invalid_promotion_outcome:"+",".join(v.reasons))
        path=Path(path); path.parent.mkdir(parents=True,exist_ok=True); temp=path.with_suffix(path.suffix+".tmp")
        temp.write_text(json.dumps(outcome,sort_keys=True,indent=2)+"\n"); temp.replace(path); return path
    @staticmethod
    def learning_event(outcome):
        v=SealedPromotionOutcome.verify(outcome)
        if not v.ok: raise PromotionOutcomeError("unverified_outcome_for_learning")
        failed=[x["check_id"] for x in outcome.get("check_results") or [] if x.get("status")!="passed"]
        if outcome.get("observed_ref_after")!=outcome.get("expected_head_commit"): failed.append("promotion_ref_mismatch")
        if outcome.get("artifact_observed") is not True: failed.append("promotion_artifact_not_observed")
        if outcome.get("release_observed") is not True: failed.append("promotion_release_not_observed")
        return {"event_type":"trusted_promotion_outcome","outcome":outcome.get("promotion_status"),"failed_checks":sorted(dict.fromkeys(failed)),"packet_fingerprint":outcome.get("packet_fingerprint"),"outcome_fingerprint":outcome.get("outcome_fingerprint"),"advisory_only":True}
