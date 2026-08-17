from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json,re
class SelectionBoundNextStepError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
def _h(v): return hashlib.sha256(v).hexdigest()
class SelectionBoundNextStep:
    SAFE_STEP=re.compile(r"^[a-z0-9][a-z0-9.-]{2,79}$")
    @staticmethod
    def _verify_selection(s):
        s=dict(s or {}); r=[]; fp=str(s.get("stable_parent_selection_fingerprint") or ""); m=dict(s); m.pop("stable_parent_selection_fingerprint",None)
        if s.get("schema_version")!=1:r.append("selection_schema_version")
        if len(fp)!=64:r.append("stable_parent_selection_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("stable_parent_selection_fingerprint_mismatch")
        if len(str(s.get("selected_parent_sha") or ""))!=40:r.append("selected_parent_sha_required")
        if s.get("selected_classification")!="verified_stable":r.append("selected_parent_must_be_verified_stable")
        for k in ("pending_candidates_are_skipped","completed_non_success_candidates_are_skipped","fallback_to_latest_verified_stable","decision_advisory_only"):
            if s.get(k) is not True:r.append(k+"_required")
        for k in ("repository_action_performed","branch_creation_performed","promotion_performed"):
            if s.get(k) is not False:r.append(k+"_must_be_false")
        return tuple(dict.fromkeys(r))
    def build(self,selection,*,step_id,step_summary,expected_artifact_version,component_version):
        s=dict(selection or {}); r=list(self._verify_selection(s)); sid=str(step_id or "").strip(); summary=str(step_summary or "").strip(); version=str(expected_artifact_version or "").strip()
        if not self.SAFE_STEP.fullmatch(sid):r.append("safe_step_id_required")
        if not summary:r.append("step_summary_required")
        if len(summary)>300:r.append("step_summary_too_long")
        if not version:r.append("expected_artifact_version_required")
        if not str(component_version or "").strip():r.append("component_version_required")
        r=tuple(dict.fromkeys(r))
        if r: raise SelectionBoundNextStepError("|".join(r))
        parent=str(s["selected_parent_sha"]); skipped=[str(x.get("candidate_sha") or "") for x in (s.get("skipped_candidates") or [])]
        prep={"schema_version":1,"component_version":str(component_version),"source":"stable_parent_fallback_selector","stable_parent_selection_fingerprint":s["stable_parent_selection_fingerprint"],"selected_parent_sha":parent,"selected_validation_run":int(s.get("selected_validation_run") or 0),"selected_validation_number":int(s.get("selected_validation_number") or 0),"skipped_candidate_shas":sorted(x for x in skipped if x),"step_id":sid,"step_summary":summary,"expected_artifact_version":version,"suggested_branch_name":"agent/"+sid.replace(".","-"),"branch_base_sha":parent,"branch_base_must_equal_selected_parent":True,"skipped_candidates_are_parent_ineligible":True,"selection_revalidation_required":True,"preparation_only":True,"branch_created":False,"files_modified":False,"repository_action_performed":False,"execution_authority":False,"branch_creation_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
        prep["selection_bound_next_step_fingerprint"]=_h(_c(prep)); return prep
    @staticmethod
    def verify(p):
        p=dict(p or {}); r=[]; fp=str(p.get("selection_bound_next_step_fingerprint") or ""); m=dict(p); m.pop("selection_bound_next_step_fingerprint",None)
        if p.get("schema_version")!=1:r.append("schema_version")
        if len(fp)!=64:r.append("selection_bound_next_step_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("selection_bound_next_step_fingerprint_mismatch")
        parent=str(p.get("selected_parent_sha") or "")
        if p.get("branch_base_sha")!=parent:r.append("branch_base_must_equal_selected_parent")
        if parent in set(p.get("skipped_candidate_shas") or []):r.append("selected_parent_cannot_be_skipped_candidate")
        for k in ("branch_base_must_equal_selected_parent","skipped_candidates_are_parent_ineligible","selection_revalidation_required","preparation_only"):
            if p.get(k) is not True:r.append(k+"_required")
        for k in ("branch_created","files_modified","repository_action_performed","execution_authority","branch_creation_authority","push_authority","merge_authority","promotion_authority"):
            if p.get(k) is not False:r.append(k+"_must_be_false")
        return Verification(not r,tuple(dict.fromkeys(r)))
