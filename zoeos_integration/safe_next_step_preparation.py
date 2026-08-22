from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json, re

class SafeNextStepPreparationError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()

class SafeNextStepPreparation:
    SAFE_STEP_ID = re.compile(r"^[a-z0-9][a-z0-9.-]{2,79}$")

    @staticmethod
    def _verify_baseline(d):
        d=dict(d or {}); rs=[]; fp=str(d.get("baseline_selection_fingerprint") or "")
        m=dict(d); m.pop("baseline_selection_fingerprint",None)
        if len(fp)!=64 or _sha(_c(m))!=fp: rs.append("baseline_selection_fingerprint_mismatch")
        selected=str(d.get("selected_parent_sha") or "")
        matches=[x for x in (d.get("candidate_facts") or []) if x.get("sha")==selected]
        if len(matches)!=1: rs.append("selected_parent_must_exist_exactly_once")
        else:
            x=matches[0]
            if x.get("status")!="completed": rs.append("selected_parent_must_be_completed")
            if x.get("conclusion")!="success": rs.append("selected_parent_must_be_successful")
            if x.get("quarantined") is not False: rs.append("selected_parent_must_not_be_quarantined")
            if x.get("eligible_as_verified_parent") is not True: rs.append("selected_parent_must_be_eligible")
        if selected in set(d.get("quarantined_candidate_shas") or []): rs.append("selected_parent_cannot_be_quarantined")
        if d.get("failed_or_incomplete_candidates_are_learning_only") is not True: rs.append("learning_only_rule_required")
        return tuple(dict.fromkeys(rs))

    def build(self, baseline_decision, *, step_id, step_summary, expected_artifact_version, component_version):
        d=dict(baseline_decision or {}); rs=list(self._verify_baseline(d))
        sid=str(step_id or "").strip(); summary=str(step_summary or "").strip(); version=str(expected_artifact_version or "").strip()
        if not self.SAFE_STEP_ID.fullmatch(sid): rs.append("safe_step_id_required")
        if not summary: rs.append("step_summary_required")
        if len(summary)>300: rs.append("step_summary_too_long")
        if not version: rs.append("expected_artifact_version_required")
        if not str(component_version or "").strip(): rs.append("component_version_required")
        selected=str(d.get("selected_parent_sha") or "")
        if len(selected)!=40: rs.append("selected_parent_sha_required")
        rs=tuple(dict.fromkeys(rs))
        if rs: raise SafeNextStepPreparationError("|".join(rs))
        out={
            "schema_version":1,"component_version":str(component_version),"source":"safe_baseline_selector",
            "baseline_selection_fingerprint":d["baseline_selection_fingerprint"],
            "selected_parent_sha":selected,"selected_parent_validation_run":int(d["selected_parent_validation_run"]),
            "selected_parent_validation_number":int(d["selected_parent_validation_number"]),
            "selected_parent_branch":str(d.get("selected_parent_branch") or ""),
            "quarantined_candidate_shas":sorted(set(d.get("quarantined_candidate_shas") or [])),
            "failed_or_incomplete_candidates_are_learning_only":True,
            "step_id":sid,"step_summary":summary,"expected_artifact_version":version,
            "suggested_branch_name":"agent/"+sid.replace(".","-"),"branch_base_sha":selected,
            "branch_base_must_equal_selected_parent":True,"branch_creation_prepared":True,"branch_created":False,
            "preparation_only":True,"requires_explicit_repository_action":True,
            "execution_authority":False,"file_modification_authority":False,"branch_creation_authority":False,
            "staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,
            "claims_branch_created":False,"claims_files_modified":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False,
        }
        out["next_step_preparation_fingerprint"]=_sha(_c(out)); return out

    @staticmethod
    def verify(p):
        p=dict(p or {}); rs=[]; fp=str(p.get("next_step_preparation_fingerprint") or "")
        m=dict(p); m.pop("next_step_preparation_fingerprint",None)
        if len(fp)!=64: rs.append("next_step_preparation_fingerprint_missing")
        elif _sha(_c(m))!=fp: rs.append("next_step_preparation_fingerprint_mismatch")
        selected=str(p.get("selected_parent_sha") or "")
        if p.get("branch_base_sha")!=selected: rs.append("branch_base_must_equal_selected_parent")
        if selected in set(p.get("quarantined_candidate_shas") or []): rs.append("selected_parent_cannot_be_quarantined")
        if p.get("branch_base_must_equal_selected_parent") is not True: rs.append("branch_base_rule_required")
        if p.get("branch_creation_prepared") is not True: rs.append("branch_preparation_required")
        if p.get("branch_created") is not False: rs.append("branch_created_must_be_false")
        if p.get("preparation_only") is not True: rs.append("preparation_only_required")
        if p.get("requires_explicit_repository_action") is not True: rs.append("explicit_repository_action_required")
        for k in ("execution_authority","file_modification_authority","branch_creation_authority","staging_authority","push_authority","merge_authority","promotion_authority","claims_branch_created","claims_files_modified","claims_pushed","claims_merged","claims_promoted"):
            if p.get(k) is not False: rs.append(k+"_must_be_false")
        return Verification(not rs,tuple(dict.fromkeys(rs)))
