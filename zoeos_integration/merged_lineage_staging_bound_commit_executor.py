from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,subprocess
class MergedLineageStagingBoundCommitExecutorError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class MergedLineageStagingBoundCommitExecutor:
    @staticmethod
    def _run(repo,*args,binary=False):
        p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=not binary,check=False)
        if p.returncode:
            err=p.stderr.decode(errors="replace") if binary else p.stderr
            raise MergedLineageStagingBoundCommitExecutorError("git_command_failed:"+" ".join(args)+":"+err.strip())
        return p.stdout
    @staticmethod
    def _verify_staging_receipt(r):
        r=dict(r or {}); q=[]; fp=str(r.get("staging_execution_fingerprint") or ""); m=dict(r); m.pop("staging_execution_fingerprint",None)
        if r.get("schema_version")!=1:q.append("staging_receipt_schema_version")
        if len(fp)!=64:q.append("staging_execution_fingerprint_missing")
        elif _h(_c(m))!=fp:q.append("staging_execution_fingerprint_mismatch")
        paths=list(r.get("staged_paths") or []); hashes=dict(r.get("staged_hashes") or {})
        if int(r.get("staged_count") or 0)!=len(paths):q.append("staged_count_mismatch")
        if set(paths)!=set(hashes):q.append("staged_hash_map_mismatch")
        src=str(r.get("selected_source_kind") or ""); rank=int(r.get("selected_source_rank") or 0)
        if src=="verified_merge_commit":
            if rank!=1:q.append("verified_merge_source_rank_must_be_one")
            if r.get("merged_lineage_choice_preserved") is not True:q.append("merged_lineage_choice_must_be_preserved")
        elif src=="verified_candidate":
            if rank!=0:q.append("verified_candidate_source_rank_must_be_zero")
            if r.get("merged_lineage_choice_preserved") is not False:q.append("candidate_choice_must_not_claim_merge_lineage")
        else:q.append("selected_source_kind_invalid")
        for k in ("selection_source_identity_preserved_through_staging","index_was_clean_before_staging","working_tree_hashes_verified_before_staging","exact_path_set_staged","staged_blob_hashes_verified","staging_performed"):
            if r.get(k) is not True:q.append(k+"_required")
        for k in ("commit_created","push_performed","merge_performed","promotion_performed"):
            if r.get(k) is not False:q.append(k+"_must_be_false")
        return tuple(dict.fromkeys(q))
    @staticmethod
    def _index_snapshot(repo):
        out=MergedLineageStagingBoundCommitExecutor._run(repo,"diff","--cached","--name-only","--diff-filter=A")
        paths=sorted(x.strip() for x in out.splitlines() if x.strip()); hashes={}
        for path in paths: hashes[path]=_h(MergedLineageStagingBoundCommitExecutor._run(repo,"show",f":{path}",binary=True))
        return paths,hashes
    def execute(self,receipt,repository,*,commit_message,component_version):
        r=dict(receipt or {}); q=list(self._verify_staging_receipt(r)); repo=Path(repository).resolve(); msg=str(commit_message or "").strip()
        if not repo.is_dir():q.append("repository_directory_required")
        if not (repo/".git").exists():q.append("git_repository_required")
        if not msg:q.append("commit_message_required")
        if len(msg)>120:q.append("commit_message_too_long")
        if not str(component_version or "").strip():q.append("component_version_required")
        q=tuple(dict.fromkeys(q))
        if q: raise MergedLineageStagingBoundCommitExecutorError("|".join(q))
        expected_paths=sorted(r["staged_paths"]); expected_hashes=dict(r["staged_hashes"]); paths,hashes=self._index_snapshot(repo)
        if paths!=expected_paths: raise MergedLineageStagingBoundCommitExecutorError("staged_path_set_mismatch")
        if hashes!=expected_hashes: raise MergedLineageStagingBoundCommitExecutorError("staged_blob_hash_mismatch")
        before=self._run(repo,"rev-parse","HEAD").strip()
        self._run(repo,"-c","user.name=ZoeOS Automation","-c","user.email=zoeos@local.invalid","commit","-m",msg,"--no-gpg-sign")
        after=self._run(repo,"rev-parse","HEAD").strip()
        committed=sorted(x.strip() for x in self._run(repo,"diff-tree","--no-commit-id","--name-only","-r",after).splitlines() if x.strip())
        if after==before: raise MergedLineageStagingBoundCommitExecutorError("commit_head_did_not_advance")
        if committed!=expected_paths: raise MergedLineageStagingBoundCommitExecutorError("committed_path_set_mismatch")
        if self._run(repo,"diff","--cached","--name-only").strip(): raise MergedLineageStagingBoundCommitExecutorError("index_not_clean_after_commit")
        out={"schema_version":1,"component_version":str(component_version),"record_kind":"merged_lineage_staging_bound_commit_execution_receipt","staging_execution_fingerprint":r["staging_execution_fingerprint"],"commit_preparation_fingerprint":r["commit_preparation_fingerprint"],"branch_name":r["branch_name"],"selected_parent_sha":r["selected_parent_sha"],"selected_source_kind":r["selected_source_kind"],"selected_source_rank":int(r["selected_source_rank"]),"merged_lineage_choice_preserved":r["merged_lineage_choice_preserved"],"selection_source_identity_preserved_through_commit":True,"parent_commit_sha":before,"commit_sha":after,"commit_message":msg,"committed_paths":expected_paths,"committed_hashes":expected_hashes,"exact_staged_set_reverified_before_commit":True,"exact_staged_hashes_reverified_before_commit":True,"exact_committed_path_set_verified":True,"index_clean_after_commit":True,"commit_created":True,"push_performed":False,"merge_performed":False,"promotion_performed":False,"remote_mutation_performed":False}
        out["commit_execution_fingerprint"]=_h(_c(out)); return out
    @staticmethod
    def verify_receipt(r):
        r=dict(r or {}); q=[]; fp=str(r.get("commit_execution_fingerprint") or ""); m=dict(r); m.pop("commit_execution_fingerprint",None)
        if r.get("schema_version")!=1:q.append("schema_version")
        if len(fp)!=64:q.append("commit_execution_fingerprint_missing")
        elif _h(_c(m))!=fp:q.append("commit_execution_fingerprint_mismatch")
        src=str(r.get("selected_source_kind") or ""); rank=int(r.get("selected_source_rank") or 0)
        if src=="verified_merge_commit":
            if rank!=1:q.append("verified_merge_source_rank_must_be_one")
            if r.get("merged_lineage_choice_preserved") is not True:q.append("merged_lineage_choice_must_be_preserved")
        elif src=="verified_candidate":
            if rank!=0:q.append("verified_candidate_source_rank_must_be_zero")
        else:q.append("selected_source_kind_invalid")
        for k in ("selection_source_identity_preserved_through_commit","exact_staged_set_reverified_before_commit","exact_staged_hashes_reverified_before_commit","exact_committed_path_set_verified","index_clean_after_commit","commit_created"):
            if r.get(k) is not True:q.append(k+"_required")
        for k in ("push_performed","merge_performed","promotion_performed","remote_mutation_performed"):
            if r.get(k) is not False:q.append(k+"_must_be_false")
        return Verification(not q,tuple(dict.fromkeys(q)))
