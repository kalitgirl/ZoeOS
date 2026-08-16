from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
from .outcome_work_queue_planner import OutcomeWorkQueuePlanner

class RouteSpecificHandlerPreparationError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()

class RouteSpecificHandlerPreparation:
    HANDLERS={
        "prepare_stable_lineage_admission":{
            "handler_kind":"stable_lineage_admission_precheck",
            "required_checks":["candidate_sha_matches_work_item","parent_sha_is_verified_stable",
                               "validation_status_completed","validation_conclusion_success",
                               "admission_record_fingerprint_required"]},
        "prepare_failed_candidate_quarantine":{
            "handler_kind":"failed_candidate_quarantine_precheck",
            "required_checks":["candidate_sha_matches_work_item","parent_sha_is_verified_stable",
                               "validation_status_completed","validation_conclusion_non_success",
                               "failed_step_present","quarantine_record_fingerprint_required"]},
        "recheck_exact_candidate_validation":{
            "handler_kind":"candidate_validation_recheck_preparation",
            "required_checks":["candidate_sha_matches_work_item","candidate_branch_matches_work_item",
                               "exact_commit_validation_must_be_refetched",
                               "no_stability_assumption_before_success"]},
    }

    def build(self,work_item,*,component_version):
        w=dict(work_item or {})
        reasons=list(OutcomeWorkQueuePlanner.verify(w).reasons)
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        kind=str(w.get("work_item_kind") or "")
        config=self.HANDLERS.get(kind)
        if config is None: reasons.append("unsupported_work_item_kind")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise RouteSpecificHandlerPreparationError("|".join(reasons))

        identity={"work_queue_fingerprint":w["work_queue_fingerprint"],
                  "handler_kind":config["handler_kind"],"candidate_sha":w["candidate_sha"]}
        prep={"schema_version":1,"component_version":str(component_version),
              "source":"outcome_work_queue_planner","work_queue_fingerprint":w["work_queue_fingerprint"],
              "candidate_sha":w["candidate_sha"],"candidate_version":str(w.get("candidate_version") or ""),
              "candidate_branch":str(w.get("candidate_branch") or ""),"verified_parent_sha":w["verified_parent_sha"],
              "validation_status":str(w.get("validation_status") or ""),
              "validation_conclusion":str(w.get("validation_conclusion") or ""),
              "validation_run":int(w.get("validation_run") or 0),
              "validation_number":int(w.get("validation_number") or 0),
              "failed_step":str(w.get("failed_step") or ""),"work_item_kind":kind,
              "handler_kind":config["handler_kind"],"required_checks":list(config["required_checks"]),
              "handler_state":"prepared","handler_can_mutate":False,"commands":[],"write_actions":[],
              "repository_action_performed":False,"lineage_mutation_performed":False,
              "learning_mutation_performed":False,"dedupe_key":_h(_c(identity)),
              "execution_authority":False,"file_modification_authority":False,
              "branch_creation_authority":False,"staging_authority":False,"push_authority":False,
              "merge_authority":False,"promotion_authority":False}
        prep["handler_preparation_fingerprint"]=_h(_c(prep))
        return prep

    @staticmethod
    def verify(prep):
        p=dict(prep or {}); r=[]; fp=str(p.get("handler_preparation_fingerprint") or "")
        m=dict(p); m.pop("handler_preparation_fingerprint",None)
        if p.get("schema_version")!=1:r.append("schema_version")
        if len(fp)!=64:r.append("handler_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("handler_preparation_fingerprint_mismatch")
        expected={"prepare_stable_lineage_admission":"stable_lineage_admission_precheck",
                  "prepare_failed_candidate_quarantine":"failed_candidate_quarantine_precheck",
                  "recheck_exact_candidate_validation":"candidate_validation_recheck_preparation"}.get(p.get("work_item_kind"))
        if p.get("handler_kind")!=expected:r.append("handler_kind_mismatch")
        if p.get("handler_state")!="prepared":r.append("handler_state_must_be_prepared")
        if p.get("handler_can_mutate") is not False:r.append("handler_can_mutate_must_be_false")
        if not list(p.get("required_checks") or []):r.append("required_checks_required")
        if list(p.get("commands") or []):r.append("commands_must_be_empty")
        if list(p.get("write_actions") or []):r.append("write_actions_must_be_empty")
        for k in ("repository_action_performed","lineage_mutation_performed","learning_mutation_performed",
                  "execution_authority","file_modification_authority","branch_creation_authority",
                  "staging_authority","push_authority","merge_authority","promotion_authority"):
            if p.get(k) is not False:r.append(k+"_must_be_false")
        return Verification(not r,tuple(dict.fromkeys(r)))
