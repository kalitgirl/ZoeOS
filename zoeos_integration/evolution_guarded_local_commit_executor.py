from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,subprocess
class EvolutionGuardedLocalCommitExecutorError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class EvolutionGuardedLocalCommitExecutor:
    @staticmethod
    def _verify_authorization(a):
        a=dict(a or {}); reasons=[]
        fp=str(a.get("commit_preparation_fingerprint") or ""); m=dict(a); m.pop("commit_preparation_fingerprint",None)
        if a.get("schema_version")!=1: reasons.append("authorization_schema_version")
        if len(fp)!=64: reasons.append("commit_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("commit_preparation_fingerprint_mismatch")
        paths=list(a.get("exact_staged_paths") or []); hashes=dict(a.get("exact_staged_hashes") or {})
        if int(a.get("exact_staged_file_count") or 0)!=len(paths): reasons.append("exact_staged_file_count_mismatch")
        if not paths: reasons.append("exact_staged_paths_required")
        if set(paths)!=set(hashes): reasons.append("exact_staged_hash_map_mismatch")
        if a.get("commit_scope")!="local_only": reasons.append("commit_scope_must_be_local_only")
        if not a.get("required_tests"): reasons.append("required_tests_missing")
        if not str(a.get("rollback_plan") or "").strip(): reasons.append("rollback_plan_missing")
        for k in ("staged_path_set_reverified","staged_blob_hashes_reverified","unstaged_tracked_tree_clean_verified","no_unexpected_untracked_files_verified","local_commit_authorized_next","authorization_only"):
            if a.get(k) is not True: reasons.append(k+"_required")
        for k in ("repository_action_performed","project_command_executed","commit_created","push_performed","merge_performed","promotion_performed"):
            if a.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    @staticmethod
    def _git(repo,*args,binary=False):
        p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=not binary)
        if p.returncode:
            err=p.stderr.decode(errors="replace") if binary else p.stderr
            raise EvolutionGuardedLocalCommitExecutorError("git_command_failed:"+ " ".join(args)+":"+err.strip())
        return p.stdout
    @classmethod
    def _staged(cls,repo):
        paths=[x.strip() for x in cls._git(repo,"diff","--cached","--name-only","--diff-filter=A").splitlines() if x.strip()]
        hashes={p:_h(cls._git(repo,"show",f":{p}",binary=True)) for p in paths}
        return sorted(paths),hashes
    @classmethod
    def _committed(cls,repo,sha):
        paths=[x.strip() for x in cls._git(repo,"diff-tree","--no-commit-id","--name-only","-r","--diff-filter=A",sha).splitlines() if x.strip()]
        hashes={p:_h(cls._git(repo,"show",f"{sha}:{p}",binary=True)) for p in paths}
        return sorted(paths),hashes
    def execute(self,a,repository,*,commit_message,component_version):
        a=dict(a or {}); reasons=list(self._verify_authorization(a)); repo=Path(repository).expanduser().resolve()
        if not repo.is_dir(): reasons.append("repository_directory_required")
        if not (repo/".git").exists(): reasons.append("git_repository_required")
        if not str(commit_message or "").strip(): reasons.append("commit_message_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise EvolutionGuardedLocalCommitExecutorError("|".join(reasons))
        expected_paths=sorted(a["exact_staged_paths"]); expected_hashes=dict(a["exact_staged_hashes"])
        paths,hashes=self._staged(repo)
        if paths!=expected_paths: raise EvolutionGuardedLocalCommitExecutorError("staged_path_set_mismatch")
        if hashes!=expected_hashes: raise EvolutionGuardedLocalCommitExecutorError("staged_blob_hash_mismatch")
        if self._git(repo,"diff","--name-only").strip(): raise EvolutionGuardedLocalCommitExecutorError("unstaged_tracked_drift_rejected")
        if self._git(repo,"ls-files","--others","--exclude-standard").strip(): raise EvolutionGuardedLocalCommitExecutorError("unexpected_untracked_files_rejected")
        before=self._git(repo,"rev-parse","HEAD").strip()
        self._git(repo,"commit","-m",str(commit_message))
        after=self._git(repo,"rev-parse","HEAD").strip()
        if after==before: raise EvolutionGuardedLocalCommitExecutorError("commit_head_did_not_advance")
        if self._git(repo,"rev-parse",f"{after}^").strip()!=before: raise EvolutionGuardedLocalCommitExecutorError("commit_parent_mismatch")
        cpaths,chashes=self._committed(repo,after)
        if cpaths!=expected_paths: raise EvolutionGuardedLocalCommitExecutorError("committed_path_set_mismatch")
        if chashes!=expected_hashes: raise EvolutionGuardedLocalCommitExecutorError("committed_blob_hash_mismatch")
        if self._git(repo,"diff","--cached","--name-only").strip(): raise EvolutionGuardedLocalCommitExecutorError("index_not_clean_after_commit")
        if self._git(repo,"diff","--name-only").strip(): raise EvolutionGuardedLocalCommitExecutorError("tracked_tree_not_clean_after_commit")
        if self._git(repo,"ls-files","--others","--exclude-standard").strip(): raise EvolutionGuardedLocalCommitExecutorError("untracked_files_after_commit")
        r={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_evolution_guarded_local_commit_receipt","commit_preparation_fingerprint":a["commit_preparation_fingerprint"],"candidate_id":str(a["candidate_id"]),"previous_head":before,"commit_sha":after,"commit_message":str(commit_message),"committed_file_count":len(cpaths),"committed_paths":cpaths,"committed_hashes":chashes,"commit_parent_verified":True,"committed_path_set_verified":True,"committed_blob_hashes_verified":True,"index_clean_after_commit_verified":True,"tracked_tree_clean_after_commit_verified":True,"no_untracked_files_after_commit_verified":True,"required_tests":list(a["required_tests"]),"rollback_plan":str(a["rollback_plan"]),"commit_scope":"local_only","commit_created":True,"push_preparation_permitted_next":True,"repository_action_performed":True,"project_command_executed":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
        r["guarded_commit_fingerprint"]=_h(_c(r)); return r
    @staticmethod
    def verify_receipt(r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("guarded_commit_fingerprint") or ""); m=dict(r); m.pop("guarded_commit_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("guarded_commit_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("guarded_commit_fingerprint_mismatch")
        paths=list(r.get("committed_paths") or []); hashes=dict(r.get("committed_hashes") or {})
        if int(r.get("committed_file_count") or 0)!=len(paths): reasons.append("committed_file_count_mismatch")
        if set(paths)!=set(hashes): reasons.append("committed_hash_map_mismatch")
        if r.get("commit_scope")!="local_only": reasons.append("commit_scope_must_be_local_only")
        for k in ("commit_parent_verified","committed_path_set_verified","committed_blob_hashes_verified","index_clean_after_commit_verified","tracked_tree_clean_after_commit_verified","no_untracked_files_after_commit_verified","commit_created","push_preparation_permitted_next","repository_action_performed"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("project_command_executed","push_performed","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
