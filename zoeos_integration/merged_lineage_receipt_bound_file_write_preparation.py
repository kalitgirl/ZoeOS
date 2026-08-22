from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json, re
class MergedLineageReceiptBoundFileWritePreparationError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class MergedLineageReceiptBoundFileWritePreparation:
    SAFE_PATH=re.compile(r"^(zoeos_integration|tests)/[A-Za-z0-9_./-]+$")
    @staticmethod
    def _verify_branch_receipt(r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("branch_action_receipt_fingerprint") or ""); m=dict(r); m.pop("branch_action_receipt_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("branch_receipt_schema_version")
        if len(fp)!=64: reasons.append("branch_action_receipt_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("branch_action_receipt_fingerprint_mismatch")
        for k in ("branch_creation_observed","branch_started_at_selected_verified_parent","selection_source_identity_preserved","selection_revalidated_at_branch_boundary"):
            if r.get(k) is not True: reasons.append(k+"_required")
        if r.get("base_sha")!=r.get("selected_parent_sha"): reasons.append("base_must_equal_selected_parent")
        if r.get("initial_head_sha")!=r.get("base_sha"): reasons.append("initial_head_must_equal_base")
        source=str(r.get("selected_source_kind") or ""); rank=int(r.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1: reasons.append("verified_merge_source_rank_must_be_one")
            if r.get("merged_lineage_choice_preserved") is not True: reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0: reasons.append("verified_candidate_source_rank_must_be_zero")
            if r.get("merged_lineage_choice_preserved") is not False: reasons.append("candidate_choice_must_not_claim_merge_lineage")
        else: reasons.append("selected_source_kind_invalid")
        for k in ("files_modified","commits_created","repository_action_performed_by_component","push_performed","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    def build(self,branch_receipt,writes,*,component_version):
        receipt=dict(branch_receipt or {}); rows=[dict(x or {}) for x in (writes or [])]; reasons=list(self._verify_branch_receipt(receipt))
        if not rows: reasons.append("write_plan_required")
        if len(rows)>16: reasons.append("write_plan_too_large")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        seen=set(); normalized=[]
        for row in rows:
            path=str(row.get("path") or "").strip(); op=str(row.get("operation") or "").strip(); hs=str(row.get("content_sha256") or "").strip().lower()
            if op!="create": reasons.append("only_create_operations_allowed")
            if not self.SAFE_PATH.fullmatch(path): reasons.append("unsafe_write_path")
            if ".." in path.split("/"): reasons.append("path_traversal_forbidden")
            if path in seen: reasons.append("duplicate_write_path")
            seen.add(path)
            if len(hs)!=64 or any(ch not in "0123456789abcdef" for ch in hs): reasons.append("content_sha256_required")
            normalized.append({"path":path,"operation":op,"content_sha256":hs})
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise MergedLineageReceiptBoundFileWritePreparationError("|".join(reasons))
        normalized.sort(key=lambda x:x["path"]); source=str(receipt["selected_source_kind"]); rank=int(receipt["selected_source_rank"])
        ident={"branch_action_receipt_fingerprint":receipt["branch_action_receipt_fingerprint"],"selected_parent_sha":receipt["selected_parent_sha"],"selected_source_kind":source,"selected_source_rank":rank,"writes":normalized}
        out={"schema_version":1,"component_version":str(component_version),"record_kind":"merged_lineage_receipt_bound_file_write_preparation","branch_action_receipt_fingerprint":receipt["branch_action_receipt_fingerprint"],"merged_lineage_next_step_fingerprint":receipt["merged_lineage_next_step_fingerprint"],"stable_parent_selection_fingerprint":receipt["stable_parent_selection_fingerprint"],"branch_name":receipt["branch_name"],"selected_parent_sha":receipt["selected_parent_sha"],"branch_base_sha":receipt["base_sha"],"initial_branch_head_sha":receipt["initial_head_sha"],"selected_source_kind":source,"selected_source_rank":rank,"merged_lineage_choice_preserved":receipt["merged_lineage_choice_preserved"],"selection_source_identity_preserved_through_write_preparation":True,"branch_receipt_revalidation_required":True,"write_count":len(normalized),"writes":normalized,"create_only":True,"allowed_path_prefixes":["zoeos_integration/","tests/"],"content_hash_binding_required":True,"preparation_only":True,"files_modified":False,"repository_action_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False,"dedupe_key":_h(_c(ident))}
        out["file_write_preparation_fingerprint"]=_h(_c(out)); return out
    @staticmethod
    def verify(p):
        p=dict(p or {}); reasons=[]; fp=str(p.get("file_write_preparation_fingerprint") or ""); m=dict(p); m.pop("file_write_preparation_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("file_write_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("file_write_preparation_fingerprint_mismatch")
        if p.get("branch_base_sha")!=p.get("selected_parent_sha"): reasons.append("branch_base_must_equal_selected_parent")
        if p.get("initial_branch_head_sha")!=p.get("branch_base_sha"): reasons.append("initial_head_must_equal_base")
        if int(p.get("write_count") or 0)!=len(p.get("writes") or []): reasons.append("write_count_mismatch")
        source=str(p.get("selected_source_kind") or ""); rank=int(p.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1: reasons.append("verified_merge_source_rank_must_be_one")
            if p.get("merged_lineage_choice_preserved") is not True: reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0: reasons.append("verified_candidate_source_rank_must_be_zero")
            if p.get("merged_lineage_choice_preserved") is not False: reasons.append("candidate_choice_must_not_claim_merge_lineage")
        else: reasons.append("selected_source_kind_invalid")
        for row in p.get("writes") or []:
            if row.get("operation")!="create": reasons.append("only_create_operations_allowed")
            path=str(row.get("path") or "")
            if not MergedLineageReceiptBoundFileWritePreparation.SAFE_PATH.fullmatch(path): reasons.append("unsafe_write_path")
            if ".." in path.split("/"): reasons.append("path_traversal_forbidden")
            if len(str(row.get("content_sha256") or ""))!=64: reasons.append("content_sha256_required")
        for k in ("selection_source_identity_preserved_through_write_preparation","branch_receipt_revalidation_required","create_only","content_hash_binding_required","preparation_only"):
            if p.get(k) is not True: reasons.append(k+"_required")
        for k in ("files_modified","repository_action_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if p.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
