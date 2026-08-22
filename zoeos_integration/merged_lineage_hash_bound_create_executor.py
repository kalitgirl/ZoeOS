from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib, json, os, tempfile

class MergedLineageHashBoundCreateExecutorError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class MergedLineageHashBoundCreateExecutor:
    PREFIXES=("zoeos_integration/","tests/")

    @staticmethod
    def verify_preparation(p):
        p=dict(p or {}); reasons=[]
        fp=str(p.get("file_write_preparation_fingerprint") or "")
        m=dict(p); m.pop("file_write_preparation_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("preparation_schema_version")
        if len(fp)!=64: reasons.append("file_write_preparation_fingerprint_missing")
        elif _sha(_canonical(m))!=fp: reasons.append("file_write_preparation_fingerprint_mismatch")
        if p.get("create_only") is not True: reasons.append("create_only_required")
        if p.get("content_hash_binding_required") is not True: reasons.append("content_hash_binding_required")
        if p.get("branch_receipt_revalidation_required") is not True: reasons.append("branch_receipt_revalidation_required")
        if p.get("selection_source_identity_preserved_through_write_preparation") is not True:
            reasons.append("selection_source_identity_preserved_required")
        source=str(p.get("selected_source_kind") or "")
        rank=int(p.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1: reasons.append("verified_merge_source_rank_must_be_one")
            if p.get("merged_lineage_choice_preserved") is not True: reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0: reasons.append("verified_candidate_source_rank_must_be_zero")
            if p.get("merged_lineage_choice_preserved") is not False: reasons.append("candidate_choice_must_not_claim_merge_lineage")
        else:
            reasons.append("selected_source_kind_invalid")
        if int(p.get("write_count") or 0)!=len(p.get("writes") or []): reasons.append("write_count_mismatch")
        for row in p.get("writes") or []:
            path=str(row.get("path") or "")
            if row.get("operation")!="create": reasons.append("only_create_operations_allowed")
            if not any(path.startswith(prefix) for prefix in MergedLineageHashBoundCreateExecutor.PREFIXES): reasons.append("unsafe_write_path")
            if ".." in path.split("/"): reasons.append("path_traversal_forbidden")
            hs=str(row.get("content_sha256") or "")
            if len(hs)!=64: reasons.append("content_sha256_required")
        for key in ("files_modified","repository_action_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if p.get(key) is not False: reasons.append(key+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))

    @staticmethod
    def _workspace_root(path):
        root=Path(path).expanduser().resolve(); root.mkdir(parents=True,exist_ok=True)
        if not root.is_dir(): raise MergedLineageHashBoundCreateExecutorError("workspace_must_be_directory")
        return root

    @staticmethod
    def _resolve_target(root,relative_path):
        target=(root/relative_path).resolve()
        try: target.relative_to(root)
        except ValueError as exc: raise MergedLineageHashBoundCreateExecutorError("target_escapes_workspace") from exc
        return target

    def execute(self,preparation,content_by_path,workspace,*,component_version):
        prep=dict(preparation or {}); reasons=list(self.verify_preparation(prep).reasons)
        contents=dict(content_by_path or {})
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        planned={row["path"]:row for row in prep.get("writes") or []}
        if set(contents)!=set(planned): reasons.append("content_path_set_mismatch")
        verified={}
        for path,row in planned.items():
            if path not in contents: continue
            raw=contents[path]
            if isinstance(raw,str): raw=raw.encode("utf-8")
            if not isinstance(raw,(bytes,bytearray)):
                reasons.append("content_must_be_bytes_or_text"); continue
            raw=bytes(raw)
            if _sha(raw)!=str(row["content_sha256"]).lower(): reasons.append("content_hash_mismatch")
            verified[path]=raw
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise MergedLineageHashBoundCreateExecutorError("|".join(reasons))
        root=self._workspace_root(workspace)
        targets={}
        for path in sorted(planned):
            target=self._resolve_target(root,path)
            if target.exists(): raise MergedLineageHashBoundCreateExecutorError("target_already_exists")
            targets[path]=target
        written=[]
        try:
            for path in sorted(targets):
                target=targets[path]; target.parent.mkdir(parents=True,exist_ok=True)
                fd,tmp=tempfile.mkstemp(prefix=f".{target.name}.",suffix=".tmp",dir=str(target.parent))
                try:
                    with os.fdopen(fd,"wb") as handle:
                        handle.write(verified[path]); handle.flush(); os.fsync(handle.fileno())
                    if target.exists(): raise MergedLineageHashBoundCreateExecutorError("target_appeared_during_write")
                    os.replace(tmp,target)
                finally:
                    if os.path.exists(tmp): os.unlink(tmp)
                if _sha(target.read_bytes())!=planned[path]["content_sha256"]:
                    raise MergedLineageHashBoundCreateExecutorError("post_write_hash_mismatch")
                written.append(path)
            receipt={
                "schema_version":1,
                "component_version":str(component_version),
                "record_kind":"merged_lineage_hash_bound_create_execution_receipt",
                "file_write_preparation_fingerprint":prep["file_write_preparation_fingerprint"],
                "branch_action_receipt_fingerprint":prep["branch_action_receipt_fingerprint"],
                "stable_parent_selection_fingerprint":prep["stable_parent_selection_fingerprint"],
                "branch_name":prep["branch_name"],
                "selected_parent_sha":prep["selected_parent_sha"],
                "selected_source_kind":prep["selected_source_kind"],
                "selected_source_rank":int(prep["selected_source_rank"]),
                "merged_lineage_choice_preserved":prep["merged_lineage_choice_preserved"],
                "selection_source_identity_preserved_through_execution":True,
                "write_count":len(written),
                "written_paths":written,
                "written_hashes":{path:_sha(targets[path].read_bytes()) for path in written},
                "all_targets_were_absent_before_write":True,
                "all_content_hashes_matched_before_write":True,
                "all_post_write_hashes_verified":True,
                "atomic_file_replacement_used":True,
                "workspace_only_file_mutation":True,
                "repository_action_performed":False,
                "git_command_executed":False,
                "staging_performed":False,
                "commit_created":False,
                "push_performed":False,
                "merge_performed":False,
                "promotion_performed":False,
            }
            receipt["file_write_execution_fingerprint"]=_sha(_canonical(receipt))
            return receipt
        except Exception:
            for path in reversed(written):
                target=targets[path]
                if target.exists(): target.unlink()
            raise

    @staticmethod
    def verify_receipt(r):
        r=dict(r or {}); reasons=[]
        fp=str(r.get("file_write_execution_fingerprint") or "")
        m=dict(r); m.pop("file_write_execution_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("file_write_execution_fingerprint_missing")
        elif _sha(_canonical(m))!=fp: reasons.append("file_write_execution_fingerprint_mismatch")
        source=str(r.get("selected_source_kind") or ""); rank=int(r.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1: reasons.append("verified_merge_source_rank_must_be_one")
            if r.get("merged_lineage_choice_preserved") is not True: reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0: reasons.append("verified_candidate_source_rank_must_be_zero")
            if r.get("merged_lineage_choice_preserved") is not False: reasons.append("candidate_choice_must_not_claim_merge_lineage")
        else: reasons.append("selected_source_kind_invalid")
        if int(r.get("write_count") or 0)!=len(r.get("written_paths") or []): reasons.append("write_count_mismatch")
        if set(r.get("written_paths") or [])!=set((r.get("written_hashes") or {}).keys()): reasons.append("written_hash_map_mismatch")
        for key in ("selection_source_identity_preserved_through_execution","all_targets_were_absent_before_write","all_content_hashes_matched_before_write","all_post_write_hashes_verified","atomic_file_replacement_used","workspace_only_file_mutation"):
            if r.get(key) is not True: reasons.append(key+"_required")
        for key in ("repository_action_performed","git_command_executed","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if r.get(key) is not False: reasons.append(key+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
