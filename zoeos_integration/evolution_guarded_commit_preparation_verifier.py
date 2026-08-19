from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,subprocess
class EvolutionGuardedCommitPreparationVerifierError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class EvolutionGuardedCommitPreparationVerifier:
    @staticmethod
    def _verify_receipt(r):
        r=dict(r or {}); reasons=[]
        fp=str(r.get("guarded_staging_fingerprint") or "")
        m=dict(r); m.pop("guarded_staging_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("staging_receipt_schema_version")
        if len(fp)!=64: reasons.append("guarded_staging_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("guarded_staging_fingerprint_mismatch")
        paths=list(r.get("staged_paths") or []); hashes=dict(r.get("staged_hashes") or {})
        if int(r.get("staged_file_count") or 0)!=len(paths): reasons.append("staged_file_count_mismatch")
        if not paths: reasons.append("staged_paths_required")
        if set(paths)!=set(hashes): reasons.append("staged_hash_map_mismatch")
        if not r.get("required_tests"): reasons.append("required_tests_missing")
        if not str(r.get("rollback_plan") or "").strip(): reasons.append("rollback_plan_missing")
        for k in ("index_clean_before_staging_verified","tracked_working_tree_clean_before_staging_verified","untracked_path_set_reverified","authorized_hashes_reverified","exact_path_set_staged","staged_blob_hashes_verified","staging_performed","commit_preparation_permitted_next","repository_action_performed"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("project_command_executed","commit_created","push_performed","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    @staticmethod
    def _git(repo,*args,binary=False):
        p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=not binary)
        if p.returncode:
            err=p.stderr.decode(errors="replace") if binary else p.stderr
            raise EvolutionGuardedCommitPreparationVerifierError("git_command_failed:"+ " ".join(args)+":"+err.strip())
        return p.stdout
    @classmethod
    def _staged(cls,repo):
        paths=[x.strip() for x in cls._git(repo,"diff","--cached","--name-only","--diff-filter=A").splitlines() if x.strip()]
        hashes={}
        for path in paths:
            hashes[path]=_h(cls._git(repo,"show",f":{path}",binary=True))
        return sorted(paths),hashes
    def verify(self,receipt,repository,*,component_version):
        r=dict(receipt or {}); reasons=list(self._verify_receipt(r)); repo=Path(repository).expanduser().resolve()
        if not repo.is_dir(): reasons.append("repository_directory_required")
        if not (repo/".git").exists(): reasons.append("git_repository_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise EvolutionGuardedCommitPreparationVerifierError("|".join(reasons))
        paths,hashes=self._staged(repo)
        if paths!=sorted(r["staged_paths"]): raise EvolutionGuardedCommitPreparationVerifierError("staged_path_set_mismatch")
        if hashes!=dict(r["staged_hashes"]): raise EvolutionGuardedCommitPreparationVerifierError("staged_blob_hash_mismatch")
        if self._git(repo,"diff","--name-only").strip(): raise EvolutionGuardedCommitPreparationVerifierError("unstaged_tracked_drift_rejected")
        if self._git(repo,"ls-files","--others","--exclude-standard").strip(): raise EvolutionGuardedCommitPreparationVerifierError("unexpected_untracked_files_rejected")
        a={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_evolution_guarded_commit_preparation_authorization","guarded_staging_fingerprint":r["guarded_staging_fingerprint"],"candidate_id":str(r["candidate_id"]),"exact_staged_file_count":len(paths),"exact_staged_paths":paths,"exact_staged_hashes":hashes,"staged_path_set_reverified":True,"staged_blob_hashes_reverified":True,"unstaged_tracked_tree_clean_verified":True,"no_unexpected_untracked_files_verified":True,"required_tests":list(r["required_tests"]),"rollback_plan":str(r["rollback_plan"]),"commit_scope":"local_only","local_commit_authorized_next":True,"authorization_only":True,"repository_action_performed":False,"project_command_executed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
        a["commit_preparation_fingerprint"]=_h(_c(a)); return a
    @staticmethod
    def verify_authorization(a):
        a=dict(a or {}); reasons=[]
        fp=str(a.get("commit_preparation_fingerprint") or ""); m=dict(a); m.pop("commit_preparation_fingerprint",None)
        if a.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("commit_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("commit_preparation_fingerprint_mismatch")
        paths=list(a.get("exact_staged_paths") or []); hashes=dict(a.get("exact_staged_hashes") or {})
        if int(a.get("exact_staged_file_count") or 0)!=len(paths): reasons.append("exact_staged_file_count_mismatch")
        if set(paths)!=set(hashes): reasons.append("exact_staged_hash_map_mismatch")
        if a.get("commit_scope")!="local_only": reasons.append("commit_scope_must_be_local_only")
        for k in ("staged_path_set_reverified","staged_blob_hashes_reverified","unstaged_tracked_tree_clean_verified","no_unexpected_untracked_files_verified","local_commit_authorized_next","authorization_only"):
            if a.get(k) is not True: reasons.append(k+"_required")
        for k in ("repository_action_performed","project_command_executed","commit_created","push_performed","merge_performed","promotion_performed"):
            if a.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
