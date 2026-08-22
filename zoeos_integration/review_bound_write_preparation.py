from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json
from .receipt_bound_branch_state_preflight import ReceiptBoundBranchStatePreflight

class ReviewBoundWritePreparationError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()

class ReviewBoundWritePreparation:
    @staticmethod
    def _safe(path):
        p=Path(str(path))
        if p.is_absolute() or ".." in p.parts: raise ReviewBoundWritePreparationError("reviewed_scope_path_escape")
        s=p.as_posix()
        if not s or s==".": raise ReviewBoundWritePreparationError("reviewed_scope_path_invalid")
        return s

    @staticmethod
    def _scope_reasons(scope):
        s=dict(scope or {}); r=[]
        fp=str(s.get("scope_contract_fingerprint") or "")
        m=dict(s); m.pop("scope_contract_fingerprint",None)
        if s.get("schema_version")!=1:r.append("scope_schema_version")
        if len(fp)!=64:r.append("scope_contract_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("scope_contract_fingerprint_mismatch")
        if s.get("scope_is_frozen") is not True:r.append("scope_must_be_frozen")
        if s.get("reviewed") is not True:r.append("scope_must_be_reviewed")
        if s.get("commands_allowed") is not False:r.append("scope_commands_allowed_must_be_false")
        if s.get("write_actions_allowed") is not False:r.append("scope_write_actions_allowed_must_be_false")
        return r

    def build(self,preflight,scope,*,reviewer_id,decision,review_note="",component_version):
        p=dict(preflight or {}); s=dict(scope or {})
        r=list(ReceiptBoundBranchStatePreflight.verify(p).reasons)+self._scope_reasons(s)
        if p.get("branch_state_clean_for_separate_write_review") is not True:r.append("clean_branch_state_required")
        reviewer=str(reviewer_id or "").strip()
        if not reviewer:r.append("reviewer_id_required")
        if decision not in {"approved","rejected"}:r.append("decision_must_be_approved_or_rejected")
        if not str(component_version or "").strip():r.append("component_version_required")
        files=tuple(self._safe(x) for x in (s.get("approved_candidate_files") or []))
        tests=tuple(str(x).strip() for x in (s.get("approved_required_test_ids") or []) if str(x).strip())
        if not files:r.append("approved_candidate_files_required")
        if not tests:r.append("approved_required_test_ids_required")
        r=tuple(dict.fromkeys(r))
        if r: raise ReviewBoundWritePreparationError("|".join(r))
        approved=decision=="approved"
        out={
            "schema_version":1,"component_version":str(component_version),
            "source":"receipt_bound_branch_state_preflight",
            "branch_state_preflight_fingerprint":p["branch_state_preflight_fingerprint"],
            "repository_action_receipt_fingerprint":p["repository_action_receipt_fingerprint"],
            "branch_name":p["branch_name"],"branch_head_sha":p["observed_head_sha"],
            "scope_contract_fingerprint":s["scope_contract_fingerprint"],
            "approved_candidate_files":list(files),"approved_required_test_ids":list(tests),
            "reviewer_id":reviewer,"decision":decision,"review_note":str(review_note or ""),
            "approved_for_patch_draft_preparation":approved,
            "patch_draft_preparation_only":True,"scope_is_frozen":True,
            "branch_head_is_frozen_for_draft":True,"requires_separate_patch_review":True,
            "requires_separate_write_action":True,
            "commands":[],"patches":[],"write_actions":[],
            "files_modified":False,"commits_created":False,"branch_moved":False,
            "execution_authority":False,"file_modification_authority":False,
            "branch_update_authority":False,"staging_authority":False,
            "push_authority":False,"merge_authority":False,"promotion_authority":False
        }
        out["write_preparation_review_fingerprint"]=_h(_c(out))
        return out

    @staticmethod
    def verify(b):
        b=dict(b or {}); r=[]
        fp=str(b.get("write_preparation_review_fingerprint") or "")
        m=dict(b); m.pop("write_preparation_review_fingerprint",None)
        if b.get("schema_version")!=1:r.append("schema_version")
        if len(fp)!=64:r.append("write_preparation_review_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("write_preparation_review_fingerprint_mismatch")
        approved=b.get("decision")=="approved"
        if b.get("decision") not in {"approved","rejected"}:r.append("invalid_decision")
        if b.get("approved_for_patch_draft_preparation") is not approved:r.append("approval_state_mismatch")
        for k in ("patch_draft_preparation_only","scope_is_frozen","branch_head_is_frozen_for_draft","requires_separate_patch_review","requires_separate_write_action"):
            if b.get(k) is not True:r.append(k+"_required")
        if not b.get("approved_candidate_files"):r.append("approved_candidate_files_required")
        if not b.get("approved_required_test_ids"):r.append("approved_required_test_ids_required")
        for k in ("commands","patches","write_actions"):
            if b.get(k):r.append(k+"_must_be_empty")
        for k in ("files_modified","commits_created","branch_moved","execution_authority","file_modification_authority","branch_update_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if b.get(k) is not False:r.append(k+"_must_be_false")
        return Verification(not r,tuple(dict.fromkeys(r)))
