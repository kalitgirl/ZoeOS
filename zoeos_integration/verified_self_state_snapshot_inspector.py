from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,subprocess
class VerifiedSelfStateSnapshotInspectorError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class VerifiedSelfStateSnapshotInspector:
    PROTECTED_BRANCHES={"main","master","production","release"}
    @staticmethod
    def _git(repo,*args):
        p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True)
        if p.returncode: raise VerifiedSelfStateSnapshotInspectorError("git_command_failed:"+" ".join(args)+":"+p.stderr.strip())
        return p.stdout.strip()
    @classmethod
    def inspect(cls,repository,*,component_version):
        repo=Path(repository).expanduser().resolve(); reasons=[]
        if not repo.is_dir(): reasons.append("repository_directory_required")
        if not (repo/".git").exists(): reasons.append("git_repository_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        if reasons: raise VerifiedSelfStateSnapshotInspectorError("|".join(reasons))
        head=cls._git(repo,"rev-parse","HEAD"); branch=cls._git(repo,"branch","--show-current")
        staged=[x for x in cls._git(repo,"diff","--cached","--name-only").splitlines() if x.strip()]
        dirty=[x for x in cls._git(repo,"diff","--name-only").splitlines() if x.strip()]
        untracked=[x for x in cls._git(repo,"ls-files","--others","--exclude-standard").splitlines() if x.strip()]
        remotes={}
        for remote in [x for x in cls._git(repo,"remote").splitlines() if x.strip()]: remotes[remote]=cls._git(repo,"remote","get-url",remote)
        clean=not staged and not dirty and not untracked; protected=branch in cls.PROTECTED_BRANCHES
        if protected: next_step="Create or switch to a non-protected evolution branch before preparing any self-modification."
        elif not clean: next_step="Do not propose a new change yet; classify and resolve the existing staged, tracked, or untracked state first."
        else: next_step="Repository is clean on a non-protected branch; inspect verified history and prepare one small reversible candidate with tests and rollback."
        s={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_verified_self_state_snapshot","repository_path":str(repo),"head_sha":head,"current_branch":branch,"protected_branch":protected,"staged_paths":sorted(staged),"tracked_dirty_paths":sorted(dirty),"untracked_paths":sorted(untracked),"clean_repository":clean,"remotes":dict(sorted(remotes.items())),"project_command_executed":False,"repository_action_performed":False,"network_action_performed":False,"code_modified":False,"push_performed":False,"merge_performed":False,"promotion_performed":False,"self_inspection_ready":True,"next_safe_step":next_step}
        s["self_state_fingerprint"]=_h(_c(s)); return s
    @staticmethod
    def verify(s):
        s=dict(s or {});reasons=[];fp=str(s.get("self_state_fingerprint") or "");m=dict(s);m.pop("self_state_fingerprint",None)
        if s.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("self_state_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("self_state_fingerprint_mismatch")
        if len(str(s.get("head_sha") or ""))!=40: reasons.append("head_sha_invalid")
        if not str(s.get("current_branch") or "").strip(): reasons.append("current_branch_required")
        if not str(s.get("next_safe_step") or "").strip(): reasons.append("next_safe_step_required")
        if s.get("self_inspection_ready") is not True: reasons.append("self_inspection_ready_required")
        for k in ("project_command_executed","repository_action_performed","network_action_performed","code_modified","push_performed","merge_performed","promotion_performed"):
            if s.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
