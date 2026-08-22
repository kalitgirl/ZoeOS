from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,subprocess
class EvolutionGuardedPushPreparationVerifierError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class EvolutionGuardedPushPreparationVerifier:
    PROTECTED={"main","master","develop","development","production","release"}
    @staticmethod
    def _verify_receipt(r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("guarded_commit_fingerprint") or ""); m=dict(r); m.pop("guarded_commit_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("commit_receipt_schema_version")
        if len(fp)!=64: reasons.append("guarded_commit_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("guarded_commit_fingerprint_mismatch")
        paths=list(r.get("committed_paths") or []); hashes=dict(r.get("committed_hashes") or {})
        if int(r.get("committed_file_count") or 0)!=len(paths): reasons.append("committed_file_count_mismatch")
        if not paths: reasons.append("committed_paths_required")
        if set(paths)!=set(hashes): reasons.append("committed_hash_map_mismatch")
        if r.get("commit_scope")!="local_only": reasons.append("commit_scope_must_be_local_only")
        for k in ("commit_parent_verified","committed_path_set_verified","committed_blob_hashes_verified","index_clean_after_commit_verified","tracked_tree_clean_after_commit_verified","no_untracked_files_after_commit_verified","commit_created","push_preparation_permitted_next","repository_action_performed"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("project_command_executed","push_performed","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    @staticmethod
    def _git(repo,*args,binary=False):
        p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=not binary)
        if p.returncode:
            err=p.stderr.decode(errors="replace") if binary else p.stderr
            raise EvolutionGuardedPushPreparationVerifierError("git_command_failed:"+ " ".join(args)+":"+err.strip())
        return p.stdout
    @classmethod
    def _committed(cls,repo,sha):
        paths=[x.strip() for x in cls._git(repo,"diff-tree","--no-commit-id","--name-only","-r","--diff-filter=A",sha).splitlines() if x.strip()]
        hashes={p:_h(cls._git(repo,"show",f"{sha}:{p}",binary=True)) for p in paths}
        return sorted(paths),hashes
    def verify(self,r,repository,*,remote_name,expected_remote_url,target_branch,component_version):
        r=dict(r or {}); reasons=list(self._verify_receipt(r)); repo=Path(repository).expanduser().resolve()
        if not repo.is_dir(): reasons.append("repository_directory_required")
        if not (repo/".git").exists(): reasons.append("git_repository_required")
        if not str(remote_name or "").strip(): reasons.append("remote_name_required")
        if not str(expected_remote_url or "").strip(): reasons.append("expected_remote_url_required")
        if not str(target_branch or "").strip(): reasons.append("target_branch_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise EvolutionGuardedPushPreparationVerifierError("|".join(reasons))
        head=self._git(repo,"rev-parse","HEAD").strip()
        if head!=str(r["commit_sha"]): raise EvolutionGuardedPushPreparationVerifierError("local_head_mismatch")
        if self._git(repo,"rev-parse",f"{head}^").strip()!=str(r["previous_head"]): raise EvolutionGuardedPushPreparationVerifierError("commit_parent_mismatch")
        if self._git(repo,"diff","--cached","--name-only").strip(): raise EvolutionGuardedPushPreparationVerifierError("index_not_clean")
        if self._git(repo,"diff","--name-only").strip(): raise EvolutionGuardedPushPreparationVerifierError("tracked_working_tree_not_clean")
        if self._git(repo,"ls-files","--others","--exclude-standard").strip(): raise EvolutionGuardedPushPreparationVerifierError("untracked_files_present")
        paths,hashes=self._committed(repo,head)
        if paths!=sorted(r["committed_paths"]): raise EvolutionGuardedPushPreparationVerifierError("committed_path_set_mismatch")
        if hashes!=dict(r["committed_hashes"]): raise EvolutionGuardedPushPreparationVerifierError("committed_blob_hash_mismatch")
        branch=self._git(repo,"symbolic-ref","--quiet","--short","HEAD").strip()
        if not branch: raise EvolutionGuardedPushPreparationVerifierError("detached_head_rejected")
        if branch in self.PROTECTED: raise EvolutionGuardedPushPreparationVerifierError("protected_branch_rejected")
        if str(target_branch)!=branch: raise EvolutionGuardedPushPreparationVerifierError("target_branch_must_equal_current_branch")
        url=self._git(repo,"remote","get-url",str(remote_name)).strip()
        if url!=str(expected_remote_url): raise EvolutionGuardedPushPreparationVerifierError("remote_url_mismatch")
        a={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_evolution_guarded_push_preparation_authorization","guarded_commit_fingerprint":r["guarded_commit_fingerprint"],"candidate_id":str(r["candidate_id"]),"commit_sha":head,"previous_head":str(r["previous_head"]),"committed_file_count":len(paths),"committed_paths":paths,"committed_hashes":hashes,"local_head_verified":True,"commit_parent_reverified":True,"committed_path_set_reverified":True,"committed_blob_hashes_reverified":True,"clean_repository_state_verified":True,"remote_name":str(remote_name),"remote_url":url,"remote_url_verified":True,"source_branch":branch,"target_branch":str(target_branch),"protected_branch_excluded":True,"force_push_allowed":False,"delete_remote_branch_allowed":False,"push_authorized_next":True,"authorization_only":True,"repository_action_performed":False,"network_action_performed":False,"project_command_executed":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
        a["push_preparation_fingerprint"]=_h(_c(a)); return a
    @staticmethod
    def verify_authorization(a):
        a=dict(a or {}); reasons=[]; fp=str(a.get("push_preparation_fingerprint") or ""); m=dict(a); m.pop("push_preparation_fingerprint",None)
        if a.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("push_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("push_preparation_fingerprint_mismatch")
        if a.get("source_branch")!=a.get("target_branch"): reasons.append("source_target_branch_mismatch")
        for k in ("local_head_verified","commit_parent_reverified","committed_path_set_reverified","committed_blob_hashes_reverified","clean_repository_state_verified","remote_url_verified","protected_branch_excluded","push_authorized_next","authorization_only"):
            if a.get(k) is not True: reasons.append(k+"_required")
        for k in ("force_push_allowed","delete_remote_branch_allowed","repository_action_performed","network_action_performed","project_command_executed","push_performed","merge_performed","promotion_performed"):
            if a.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
