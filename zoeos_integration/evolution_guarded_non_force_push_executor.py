from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,subprocess
class EvolutionGuardedNonForcePushExecutorError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class EvolutionGuardedNonForcePushExecutor:
    PROTECTED={"main","master","develop","development","production","release"}
    @staticmethod
    def _verify_authorization(a):
        a=dict(a or {}); reasons=[]; fp=str(a.get("push_preparation_fingerprint") or ""); m=dict(a); m.pop("push_preparation_fingerprint",None)
        if a.get("schema_version")!=1: reasons.append("authorization_schema_version")
        if len(fp)!=64: reasons.append("push_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("push_preparation_fingerprint_mismatch")
        if a.get("source_branch")!=a.get("target_branch"): reasons.append("source_target_branch_mismatch")
        if a.get("target_branch") in EvolutionGuardedNonForcePushExecutor.PROTECTED: reasons.append("protected_branch_rejected")
        for k in ("local_head_verified","commit_parent_reverified","committed_path_set_reverified","committed_blob_hashes_reverified","clean_repository_state_verified","remote_url_verified","protected_branch_excluded","push_authorized_next","authorization_only"):
            if a.get(k) is not True: reasons.append(k+"_required")
        for k in ("force_push_allowed","delete_remote_branch_allowed","repository_action_performed","network_action_performed","project_command_executed","push_performed","merge_performed","promotion_performed"):
            if a.get(k) is not False: reasons.append(k+"_must_be_false")
        for k in ("commit_sha","previous_head","remote_name","remote_url","target_branch"):
            if not str(a.get(k) or "").strip(): reasons.append(k+"_required")
        return tuple(dict.fromkeys(reasons))
    @staticmethod
    def _git(repo,*args):
        p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True)
        if p.returncode: raise EvolutionGuardedNonForcePushExecutorError("git_command_failed:"+" ".join(args)+":"+p.stderr.strip())
        return p.stdout
    @classmethod
    def _remote_tip(cls,repo,remote,branch):
        out=cls._git(repo,"ls-remote","--heads",remote,f"refs/heads/{branch}").strip()
        return None if not out else out.split()[0]
    def execute(self,a,repository,*,component_version):
        a=dict(a or {}); reasons=list(self._verify_authorization(a)); repo=Path(repository).expanduser().resolve()
        if not repo.is_dir(): reasons.append("repository_directory_required")
        if not (repo/".git").exists(): reasons.append("git_repository_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise EvolutionGuardedNonForcePushExecutorError("|".join(reasons))
        head=self._git(repo,"rev-parse","HEAD").strip()
        if head!=str(a["commit_sha"]): raise EvolutionGuardedNonForcePushExecutorError("local_head_mismatch")
        branch=self._git(repo,"symbolic-ref","--quiet","--short","HEAD").strip()
        if branch!=str(a["target_branch"]): raise EvolutionGuardedNonForcePushExecutorError("target_branch_mismatch")
        if branch in self.PROTECTED: raise EvolutionGuardedNonForcePushExecutorError("protected_branch_rejected")
        remote=str(a["remote_name"]); url=self._git(repo,"remote","get-url",remote).strip()
        if url!=str(a["remote_url"]): raise EvolutionGuardedNonForcePushExecutorError("remote_url_mismatch")
        if self._git(repo,"diff","--cached","--name-only").strip(): raise EvolutionGuardedNonForcePushExecutorError("index_not_clean")
        if self._git(repo,"diff","--name-only").strip(): raise EvolutionGuardedNonForcePushExecutorError("tracked_working_tree_not_clean")
        if self._git(repo,"ls-files","--others","--exclude-standard").strip(): raise EvolutionGuardedNonForcePushExecutorError("untracked_files_present")
        before=self._remote_tip(repo,remote,branch); prev=str(a["previous_head"])
        if before is not None and before!=prev: raise EvolutionGuardedNonForcePushExecutorError("remote_tip_not_expected_previous_head")
        self._git(repo,"push","--porcelain",remote,f"HEAD:refs/heads/{branch}")
        after=self._remote_tip(repo,remote,branch)
        if after!=head: raise EvolutionGuardedNonForcePushExecutorError("remote_tip_after_push_mismatch")
        r={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_evolution_guarded_non_force_push_receipt","push_preparation_fingerprint":a["push_preparation_fingerprint"],"candidate_id":str(a["candidate_id"]),"commit_sha":head,"previous_head":prev,"remote_name":remote,"remote_url":url,"source_branch":branch,"target_branch":branch,"remote_tip_before_push":before,"remote_tip_after_push":after,"local_head_reverified":True,"clean_repository_state_reverified":True,"remote_url_reverified":True,"remote_fast_forward_precondition_verified":True,"exact_refspec_used":True,"force_push_used":False,"remote_branch_deletion_used":False,"remote_tip_after_push_verified":True,"push_performed":True,"network_action_performed":True,"repository_action_performed":True,"merge_performed":False,"promotion_performed":False}
        r["guarded_push_fingerprint"]=_h(_c(r)); return r
    @staticmethod
    def verify_receipt(r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("guarded_push_fingerprint") or ""); m=dict(r); m.pop("guarded_push_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("guarded_push_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("guarded_push_fingerprint_mismatch")
        if r.get("source_branch")!=r.get("target_branch"): reasons.append("source_target_branch_mismatch")
        if r.get("remote_tip_after_push")!=r.get("commit_sha"): reasons.append("remote_tip_must_equal_commit_sha")
        for k in ("local_head_reverified","clean_repository_state_reverified","remote_url_reverified","remote_fast_forward_precondition_verified","exact_refspec_used","remote_tip_after_push_verified","push_performed","network_action_performed","repository_action_performed"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("force_push_used","remote_branch_deletion_used","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
