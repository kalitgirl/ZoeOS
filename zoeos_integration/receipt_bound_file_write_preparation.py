from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json,re

class ReceiptBoundFileWritePreparationError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()

class ReceiptBoundFileWritePreparation:
    SAFE_PATH=re.compile(r"^(zoeos_integration|tests)/[A-Za-z0-9_./-]+$")

    @staticmethod
    def _verify_branch_receipt(r):
        r=dict(r or {}); reasons=[]
        fp=str(r.get("branch_action_receipt_fingerprint") or "")
        m=dict(r); m.pop("branch_action_receipt_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("branch_receipt_schema_version")
        if len(fp)!=64: reasons.append("branch_action_receipt_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("branch_action_receipt_fingerprint_mismatch")
        if r.get("branch_creation_observed") is not True: reasons.append("branch_creation_observed_required")
        if r.get("branch_started_at_selected_verified_parent") is not True: reasons.append("verified_parent_branch_start_required")
        if r.get("base_sha")!=r.get("selected_parent_sha"): reasons.append("base_must_equal_selected_parent")
        if r.get("initial_head_sha")!=r.get("base_sha"): reasons.append("initial_head_must_equal_base")
        for k in ("files_modified","commits_created","execution_authority","file_modification_authority","branch_creation_authority","push_authority","merge_authority","promotion_authority"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def build(self,branch_receipt,writes,*,component_version):
        receipt=dict(branch_receipt or {}); rows=[dict(x or {}) for x in (writes or [])]
        reasons=list(self._verify_branch_receipt(receipt))
        if not rows: reasons.append("write_plan_required")
        if len(rows)>16: reasons.append("write_plan_too_large")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        seen=set(); normalized=[]
        for row in rows:
            path=str(row.get("path") or "").strip()
            op=str(row.get("operation") or "").strip()
            hs=str(row.get("content_sha256") or "").strip().lower()
            if op!="create": reasons.append("only_create_operations_allowed")
            if not self.SAFE_PATH.fullmatch(path): reasons.append("unsafe_write_path")
            if ".." in path.split("/"): reasons.append("path_traversal_forbidden")
            if path in seen: reasons.append("duplicate_write_path")
            seen.add(path)
            if len(hs)!=64 or any(ch not in "0123456789abcdef" for ch in hs): reasons.append("content_sha256_required")
            normalized.append({"path":path,"operation":op,"content_sha256":hs})
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise ReceiptBoundFileWritePreparationError("|".join(reasons))
        normalized.sort(key=lambda x:x["path"])
        ident={"branch_action_receipt_fingerprint":receipt["branch_action_receipt_fingerprint"],"branch_name":receipt["branch_name"],"base_sha":receipt["base_sha"],"writes":normalized}
        out={"schema_version":1,"component_version":str(component_version),"record_kind":"receipt_bound_file_write_preparation",
             "branch_action_receipt_fingerprint":receipt["branch_action_receipt_fingerprint"],"branch_name":receipt["branch_name"],
             "selected_parent_sha":receipt["selected_parent_sha"],"branch_base_sha":receipt["base_sha"],"initial_branch_head_sha":receipt["initial_head_sha"],
             "write_count":len(normalized),"writes":normalized,"create_only":True,"allowed_path_prefixes":["zoeos_integration/","tests/"],
             "content_hash_binding_required":True,"branch_receipt_revalidation_required":True,"preparation_only":True,
             "files_modified":False,"repository_action_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False,
             "dedupe_key":_h(_c(ident))}
        out["file_write_preparation_fingerprint"]=_h(_c(out)); return out

    @staticmethod
    def verify(p):
        p=dict(p or {}); reasons=[]
        fp=str(p.get("file_write_preparation_fingerprint") or "")
        m=dict(p); m.pop("file_write_preparation_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("file_write_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("file_write_preparation_fingerprint_mismatch")
        if p.get("branch_base_sha")!=p.get("selected_parent_sha"): reasons.append("branch_base_must_equal_selected_parent")
        if p.get("initial_branch_head_sha")!=p.get("branch_base_sha"): reasons.append("initial_head_must_equal_base")
        if int(p.get("write_count") or 0)!=len(p.get("writes") or []): reasons.append("write_count_mismatch")
        for row in p.get("writes") or []:
            if row.get("operation")!="create": reasons.append("only_create_operations_allowed")
            path=str(row.get("path") or "")
            if not ReceiptBoundFileWritePreparation.SAFE_PATH.fullmatch(path): reasons.append("unsafe_write_path")
            if ".." in path.split("/"): reasons.append("path_traversal_forbidden")
            if len(str(row.get("content_sha256") or ""))!=64: reasons.append("content_sha256_required")
        for k in ("create_only","content_hash_binding_required","branch_receipt_revalidation_required","preparation_only"):
            if p.get(k) is not True: reasons.append(k+"_required")
        for k in ("files_modified","repository_action_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if p.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
