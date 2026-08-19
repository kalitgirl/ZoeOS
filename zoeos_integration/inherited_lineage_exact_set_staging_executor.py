from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,subprocess

class InheritedLineageExactSetStagingExecutorError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()

class InheritedLineageExactSetStagingExecutor:
    ALLOWED_SOURCES={"verified_candidate","verified_merge_commit"}

    @staticmethod
    def _source_rank(source): return 1 if source=="verified_merge_commit" else 0

    @staticmethod
    def _run(repo,*args,binary=False):
        p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=not binary,check=False)
        if p.returncode!=0:
            err=p.stderr.decode(errors="replace") if binary else p.stderr
            raise InheritedLineageExactSetStagingExecutorError("git_command_failed:"+ " ".join(args)+":"+err.strip())
        return p.stdout

    @classmethod
    def _verify_preparation(cls,p):
        p=dict(p or {}); reasons=[]
        fp=str(p.get("commit_preparation_fingerprint") or "")
        m=dict(p); m.pop("commit_preparation_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("commit_preparation_schema_version")
        if len(fp)!=64: reasons.append("commit_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("commit_preparation_fingerprint_mismatch")
        source=str(p.get("selected_source_kind") or "")
        rank=int(p.get("selected_source_rank") or 0)
        if source not in cls.ALLOWED_SOURCES: reasons.append("selected_source_kind_invalid")
        elif rank!=cls._source_rank(source): reasons.append("selected_source_rank_mismatch")
        inherited=p.get("selected_has_inherited_lineage")
        if inherited is True:
            isrc=str(p.get("selected_inherited_source_kind") or "")
            irank=int(p.get("selected_inherited_source_rank") or 0)
            if isrc not in cls.ALLOWED_SOURCES: reasons.append("selected_inherited_source_kind_invalid")
            elif irank!=cls._source_rank(isrc): reasons.append("selected_inherited_source_rank_mismatch")
            if p.get("selected_inherited_source_identity_preserved") is not True: reasons.append("selected_inherited_identity_preservation_required")
            if p.get("inherited_source_identity_preserved_through_commit_preparation") is not True: reasons.append("inherited_commit_preparation_identity_preservation_required")
        elif inherited is False:
            if any(p.get(k) is not None for k in ("selected_inherited_source_kind","selected_inherited_source_rank","selected_inherited_source_identity_preserved","inherited_source_identity_preserved_through_commit_preparation")):
                reasons.append("non_inherited_preparation_must_not_claim_inherited_fields")
        else: reasons.append("selected_has_inherited_lineage_required")
        changes=list(p.get("observed_changes") or [])
        if int(p.get("observed_change_count") or 0)!=len(changes): reasons.append("observed_change_count_mismatch")
        for row in changes:
            if row.get("status")!="added": reasons.append("only_added_changes_allowed")
            if len(str(row.get("sha256") or ""))!=64: reasons.append("observed_sha256_required")
        for k in ("current_source_identity_preserved_through_commit_preparation","inherited_lineage_remained_integrity_only","changed_files_exactly_match_execution_receipt","changed_hashes_exactly_match_execution_receipt","added_only","staging_permitted_next","preparation_only"):
            if p.get(k) is not True: reasons.append(k+"_required")
        for k in ("staging_performed","commit_created","repository_action_performed","push_performed","merge_performed","promotion_performed"):
            if p.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _workspace_hash(repo,path):
        target=(repo/path).resolve()
        try: target.relative_to(repo)
        except ValueError as exc: raise InheritedLineageExactSetStagingExecutorError("target_escapes_repository") from exc
        if not target.is_file(): raise InheritedLineageExactSetStagingExecutorError("authorized_file_missing")
        return _h(target.read_bytes())

    @staticmethod
    def _staged(repo):
        out=InheritedLineageExactSetStagingExecutor._run(repo,"diff","--cached","--name-only","--diff-filter=A")
        paths=[x.strip() for x in out.splitlines() if x.strip()]
        hashes={}
        for path in paths:
            blob=InheritedLineageExactSetStagingExecutor._run(repo,"show",f":{path}",binary=True)
            hashes[path]=_h(blob)
        return sorted(paths),hashes

    def execute(self,preparation,repository,*,component_version):
        p=dict(preparation or {}); reasons=list(self._verify_preparation(p))
        repo=Path(repository).expanduser().resolve()
        if not repo.is_dir(): reasons.append("repository_directory_required")
        if not (repo/".git").exists(): reasons.append("git_repository_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise InheritedLineageExactSetStagingExecutorError("|".join(reasons))
        if self._run(repo,"diff","--cached","--name-only").strip(): raise InheritedLineageExactSetStagingExecutorError("index_must_be_clean_before_staging")
        expected={row["path"]:row["sha256"] for row in p["observed_changes"]}
        for path,hs in expected.items():
            if self._workspace_hash(repo,path)!=hs: raise InheritedLineageExactSetStagingExecutorError("working_tree_hash_mismatch")
        paths=sorted(expected)
        self._run(repo,"add","--",*paths)
        staged_paths,staged_hashes=self._staged(repo)
        if staged_paths!=paths: raise InheritedLineageExactSetStagingExecutorError("staged_path_set_mismatch")
        if staged_hashes!=expected: raise InheritedLineageExactSetStagingExecutorError("staged_blob_hash_mismatch")
        inherited=bool(p["selected_has_inherited_lineage"])
        r={"schema_version":1,"component_version":str(component_version),"record_kind":"inherited_lineage_exact_set_staging_execution_receipt","commit_preparation_fingerprint":p["commit_preparation_fingerprint"],"file_write_execution_fingerprint":p["file_write_execution_fingerprint"],"branch_name":p["branch_name"],"selected_parent_sha":p["selected_parent_sha"],"selected_source_kind":p["selected_source_kind"],"selected_source_rank":int(p["selected_source_rank"]),"selected_has_inherited_lineage":inherited,"selected_inherited_source_kind":p.get("selected_inherited_source_kind"),"selected_inherited_source_rank":p.get("selected_inherited_source_rank"),"selected_inherited_source_identity_preserved":p.get("selected_inherited_source_identity_preserved"),"current_source_identity_preserved_through_staging":True,"inherited_source_identity_preserved_through_staging":True if inherited else None,"inherited_lineage_remained_integrity_only":True,"staged_count":len(paths),"staged_paths":paths,"staged_hashes":staged_hashes,"index_was_clean_before_staging":True,"working_tree_hashes_verified_before_staging":True,"exact_path_set_staged":True,"staged_blob_hashes_verified":True,"staging_performed":True,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
        r["staging_execution_fingerprint"]=_h(_c(r)); return r

    @classmethod
    def verify_receipt(cls,r):
        r=dict(r or {}); reasons=[]
        fp=str(r.get("staging_execution_fingerprint") or "")
        m=dict(r); m.pop("staging_execution_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("staging_execution_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("staging_execution_fingerprint_mismatch")
        source=str(r.get("selected_source_kind") or ""); rank=int(r.get("selected_source_rank") or 0)
        if source not in cls.ALLOWED_SOURCES: reasons.append("selected_source_kind_invalid")
        elif rank!=cls._source_rank(source): reasons.append("selected_source_rank_mismatch")
        inherited=r.get("selected_has_inherited_lineage")
        if inherited is True:
            isrc=str(r.get("selected_inherited_source_kind") or ""); irank=int(r.get("selected_inherited_source_rank") or 0)
            if isrc not in cls.ALLOWED_SOURCES: reasons.append("selected_inherited_source_kind_invalid")
            elif irank!=cls._source_rank(isrc): reasons.append("selected_inherited_source_rank_mismatch")
            if r.get("selected_inherited_source_identity_preserved") is not True: reasons.append("selected_inherited_identity_preservation_required")
            if r.get("inherited_source_identity_preserved_through_staging") is not True: reasons.append("inherited_staging_identity_preservation_required")
        elif inherited is False:
            if any(r.get(k) is not None for k in ("selected_inherited_source_kind","selected_inherited_source_rank","selected_inherited_source_identity_preserved","inherited_source_identity_preserved_through_staging")): reasons.append("non_inherited_receipt_must_not_claim_inherited_fields")
        else: reasons.append("selected_has_inherited_lineage_required")
        if int(r.get("staged_count") or 0)!=len(r.get("staged_paths") or []): reasons.append("staged_count_mismatch")
        if set(r.get("staged_paths") or [])!=set(r.get("staged_hashes") or {}): reasons.append("staged_hash_map_mismatch")
        for k in ("current_source_identity_preserved_through_staging","inherited_lineage_remained_integrity_only","index_was_clean_before_staging","working_tree_hashes_verified_before_staging","exact_path_set_staged","staged_blob_hashes_verified","staging_performed"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("commit_created","push_performed","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
