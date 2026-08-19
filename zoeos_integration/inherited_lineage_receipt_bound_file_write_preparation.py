from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json,re
class InheritedLineageReceiptBoundFileWritePreparationError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class InheritedLineageReceiptBoundFileWritePreparation:
    SAFE_PATH=re.compile(r"^(zoeos_integration|tests)/[A-Za-z0-9_./-]+$")
    ALLOWED={"verified_candidate","verified_merge_commit"}
    @staticmethod
    def _rank(s): return 1 if s=="verified_merge_commit" else 0
    @classmethod
    def _verify_receipt(cls,r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("branch_action_receipt_fingerprint") or ""); m=dict(r); m.pop("branch_action_receipt_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("branch_receipt_schema_version")
        if len(fp)!=64: reasons.append("branch_action_receipt_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("branch_action_receipt_fingerprint_mismatch")
        if r.get("base_sha")!=r.get("selected_parent_sha"): reasons.append("base_must_equal_selected_parent")
        if r.get("initial_head_sha")!=r.get("base_sha"): reasons.append("initial_head_must_equal_base")
        source=str(r.get("selected_source_kind") or ""); rank=int(r.get("selected_source_rank") or 0)
        if source not in cls.ALLOWED: reasons.append("selected_source_kind_invalid")
        elif rank!=cls._rank(source): reasons.append("selected_source_rank_mismatch")
        inherited=r.get("selected_has_inherited_lineage")
        if inherited is True:
            ins=str(r.get("selected_inherited_source_kind") or ""); inr=int(r.get("selected_inherited_source_rank") or 0)
            if ins not in cls.ALLOWED: reasons.append("selected_inherited_source_kind_invalid")
            elif inr!=cls._rank(ins): reasons.append("selected_inherited_source_rank_mismatch")
            if r.get("selected_inherited_source_identity_preserved") is not True: reasons.append("selected_inherited_identity_preservation_required")
            if r.get("inherited_source_identity_preserved_through_branch") is not True: reasons.append("inherited_source_identity_preserved_through_branch_required")
        elif inherited is False:
            if any(r.get(k) is not None for k in ("selected_inherited_source_kind","selected_inherited_source_rank","selected_inherited_source_identity_preserved","inherited_source_identity_preserved_through_branch")): reasons.append("non_inherited_receipt_must_not_claim_inherited_fields")
        else: reasons.append("selected_has_inherited_lineage_required")
        for k in ("current_source_identity_preserved_through_branch","branch_creation_observed","branch_started_at_selected_verified_parent","selection_revalidated_at_branch_boundary","inherited_lineage_remained_integrity_only","receipt_is_evidence_only"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("files_modified","commits_created","repository_action_performed_by_component","push_performed","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    def build(self,receipt,writes,*,component_version):
        r=dict(receipt or {}); rows=[dict(x or {}) for x in (writes or [])]; reasons=list(self._verify_receipt(r))
        if not rows: reasons.append("write_plan_required")
        if len(rows)>16: reasons.append("write_plan_too_large")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        seen=set(); norm=[]
        for row in rows:
            path=str(row.get("path") or "").strip(); op=str(row.get("operation") or "").strip(); hs=str(row.get("content_sha256") or "").strip().lower()
            if op!="create": reasons.append("only_create_operations_allowed")
            if not self.SAFE_PATH.fullmatch(path): reasons.append("unsafe_write_path")
            if ".." in path.split("/"): reasons.append("path_traversal_forbidden")
            if path in seen: reasons.append("duplicate_write_path")
            seen.add(path)
            if len(hs)!=64 or any(ch not in "0123456789abcdef" for ch in hs): reasons.append("content_sha256_required")
            norm.append({"path":path,"operation":op,"content_sha256":hs})
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise InheritedLineageReceiptBoundFileWritePreparationError("|".join(reasons))
        norm.sort(key=lambda x:x["path"]); inherited=bool(r["selected_has_inherited_lineage"])
        p={"schema_version":1,"component_version":str(component_version),"record_kind":"inherited_lineage_receipt_bound_file_write_preparation","branch_action_receipt_fingerprint":r["branch_action_receipt_fingerprint"],"inherited_lineage_next_step_fingerprint":r["inherited_lineage_next_step_fingerprint"],"stable_parent_selection_fingerprint":r["stable_parent_selection_fingerprint"],"branch_name":r["branch_name"],"selected_parent_sha":r["selected_parent_sha"],"branch_base_sha":r["base_sha"],"initial_branch_head_sha":r["initial_head_sha"],"selected_source_kind":r["selected_source_kind"],"selected_source_rank":int(r["selected_source_rank"]),"selected_has_inherited_lineage":inherited,"selected_inherited_source_kind":r.get("selected_inherited_source_kind"),"selected_inherited_source_rank":r.get("selected_inherited_source_rank"),"selected_inherited_source_identity_preserved":r.get("selected_inherited_source_identity_preserved"),"current_source_identity_preserved_through_write_preparation":True,"inherited_source_identity_preserved_through_write_preparation":True if inherited else None,"inherited_lineage_remained_integrity_only":True,"branch_receipt_revalidation_required":True,"write_count":len(norm),"writes":norm,"create_only":True,"allowed_path_prefixes":["zoeos_integration/","tests/"],"content_hash_binding_required":True,"preparation_only":True,"files_modified":False,"repository_action_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
        p["file_write_preparation_fingerprint"]=_h(_c(p)); return p
    @classmethod
    def verify(cls,p):
        p=dict(p or {}); reasons=[]; fp=str(p.get("file_write_preparation_fingerprint") or ""); m=dict(p); m.pop("file_write_preparation_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("file_write_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("file_write_preparation_fingerprint_mismatch")
        if p.get("branch_base_sha")!=p.get("selected_parent_sha"): reasons.append("branch_base_must_equal_selected_parent")
        if p.get("initial_branch_head_sha")!=p.get("branch_base_sha"): reasons.append("initial_head_must_equal_base")
        source=str(p.get("selected_source_kind") or ""); rank=int(p.get("selected_source_rank") or 0)
        if source not in cls.ALLOWED: reasons.append("selected_source_kind_invalid")
        elif rank!=cls._rank(source): reasons.append("selected_source_rank_mismatch")
        inherited=p.get("selected_has_inherited_lineage")
        if inherited is True:
            ins=str(p.get("selected_inherited_source_kind") or ""); inr=int(p.get("selected_inherited_source_rank") or 0)
            if ins not in cls.ALLOWED: reasons.append("selected_inherited_source_kind_invalid")
            elif inr!=cls._rank(ins): reasons.append("selected_inherited_source_rank_mismatch")
            if p.get("selected_inherited_source_identity_preserved") is not True: reasons.append("selected_inherited_identity_preservation_required")
            if p.get("inherited_source_identity_preserved_through_write_preparation") is not True: reasons.append("inherited_source_identity_preserved_through_write_preparation_required")
        elif inherited is False:
            if any(p.get(k) is not None for k in ("selected_inherited_source_kind","selected_inherited_source_rank","selected_inherited_source_identity_preserved","inherited_source_identity_preserved_through_write_preparation")): reasons.append("non_inherited_preparation_must_not_claim_inherited_fields")
        else: reasons.append("selected_has_inherited_lineage_required")
        writes=list(p.get("writes") or [])
        if int(p.get("write_count") or 0)!=len(writes): reasons.append("write_count_mismatch")
        seen=set()
        for row in writes:
            path=str(row.get("path") or "")
            if path in seen: reasons.append("duplicate_write_path")
            seen.add(path)
            if row.get("operation")!="create": reasons.append("only_create_operations_allowed")
            if not cls.SAFE_PATH.fullmatch(path): reasons.append("unsafe_write_path")
            if ".." in path.split("/"): reasons.append("path_traversal_forbidden")
            if len(str(row.get("content_sha256") or ""))!=64: reasons.append("content_sha256_required")
        for k in ("current_source_identity_preserved_through_write_preparation","inherited_lineage_remained_integrity_only","branch_receipt_revalidation_required","create_only","content_hash_binding_required","preparation_only"):
            if p.get(k) is not True: reasons.append(k+"_required")
        for k in ("files_modified","repository_action_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if p.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
