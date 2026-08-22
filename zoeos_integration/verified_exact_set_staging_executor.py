from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib, json, subprocess

class VerifiedExactSetStagingExecutorError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()

class VerifiedExactSetStagingExecutor:
    @staticmethod
    def _verify_authorization(a):
        a=dict(a or {}); reasons=[]
        fp=str(a.get("staging_preparation_fingerprint") or "")
        m=dict(a); m.pop("staging_preparation_fingerprint",None)
        if a.get("schema_version")!=1: reasons.append("authorization_schema_version")
        if len(fp)!=64: reasons.append("staging_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("staging_preparation_fingerprint_mismatch")
        files=list(a.get("exact_files") or [])
        if int(a.get("exact_file_count") or 0)!=len(files): reasons.append("exact_file_count_mismatch")
        if not files: reasons.append("exact_files_required")
        if not a.get("required_tests"): reasons.append("required_tests_missing")
        if not str(a.get("rollback_plan") or "").strip(): reasons.append("rollback_plan_missing")
        for row in files:
            if row.get("status")!="untracked": reasons.append("authorized_status_must_be_untracked")
            if len(str(row.get("sha256") or ""))!=64: reasons.append("authorized_sha256_required")
        for k in ("index_clean_verified","tracked_working_tree_clean_verified","untracked_path_set_exact","written_hashes_reverified","staging_authorized_next","authorization_only"):
            if a.get(k) is not True: reasons.append(k+"_required")
        for k in ("network_action_performed","repository_action_performed","project_command_executed","staging_performed","commit_created","push_performed"):
            if a.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    @staticmethod
    def _git(repo,*args,binary=False):
        p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=not binary,check=False)
        if p.returncode:
            err=p.stderr.decode(errors="replace") if binary else p.stderr
            raise VerifiedExactSetStagingExecutorError("git_command_failed:"+" ".join(args)+":"+err.strip())
        return p.stdout
    @staticmethod
    def _resolve(repo,path):
        target=(repo/path).resolve()
        try: target.relative_to(repo)
        except ValueError as exc: raise VerifiedExactSetStagingExecutorError("target_escapes_repository") from exc
        return target
    @classmethod
    def _staged_state(cls,repo):
        paths=[x.strip() for x in cls._git(repo,"diff","--cached","--name-only","--diff-filter=A").splitlines() if x.strip()]
        hashes={p:_h(cls._git(repo,"show",f":{p}",binary=True)) for p in paths}
        return sorted(paths),hashes
    def execute(self,authorization,repository,*,component_version):
        a=dict(authorization or {}); reasons=list(self._verify_authorization(a)); repo=Path(repository).expanduser().resolve()
        if not repo.is_dir(): reasons.append("repository_directory_required")
        if not (repo/".git").exists(): reasons.append("git_repository_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise VerifiedExactSetStagingExecutorError("|".join(reasons))
        if self._git(repo,"diff","--cached","--name-only").strip(): raise VerifiedExactSetStagingExecutorError("index_must_be_clean")
        if self._git(repo,"diff","--name-only").strip(): raise VerifiedExactSetStagingExecutorError("tracked_working_tree_must_be_clean")
        expected={str(r["path"]):str(r["sha256"]) for r in a["exact_files"]}
        untracked=[x.strip() for x in self._git(repo,"ls-files","--others","--exclude-standard").splitlines() if x.strip()]
        if set(untracked)!=set(expected): raise VerifiedExactSetStagingExecutorError("untracked_path_set_mismatch")
        for path,eh in sorted(expected.items()):
            target=self._resolve(repo,path)
            if not target.is_file(): raise VerifiedExactSetStagingExecutorError("authorized_file_missing")
            if _h(target.read_bytes())!=eh: raise VerifiedExactSetStagingExecutorError("authorized_file_hash_mismatch")
        paths=sorted(expected)
        self._git(repo,"add","--",*paths)
        staged_paths,staged_hashes=self._staged_state(repo)
        if staged_paths!=paths: raise VerifiedExactSetStagingExecutorError("staged_path_set_mismatch")
        if staged_hashes!=expected: raise VerifiedExactSetStagingExecutorError("staged_blob_hash_mismatch")
        if self._git(repo,"ls-files","--others","--exclude-standard").strip(): raise VerifiedExactSetStagingExecutorError("unexpected_untracked_after_staging")
        out={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_verified_exact_set_staging_receipt","source_staging_preparation_fingerprint":a["staging_preparation_fingerprint"],"candidate_id":str(a["candidate_id"]),"staged_file_count":len(paths),"staged_paths":paths,"staged_hashes":staged_hashes,"index_clean_before_staging_verified":True,"tracked_working_tree_clean_before_staging_verified":True,"untracked_path_set_reverified":True,"authorized_hashes_reverified":True,"exact_path_set_staged":True,"staged_blob_hashes_verified":True,"no_unexpected_untracked_after_staging":True,"required_tests":list(a["required_tests"]),"rollback_plan":str(a["rollback_plan"]),"staging_performed":True,"commit_preparation_permitted_next":True,"network_action_performed":False,"repository_action_performed":True,"project_command_executed":False,"commit_created":False,"push_performed":False}
        out["verified_staging_fingerprint"]=_h(_c(out)); return out
    @staticmethod
    def verify_receipt(r):
        r=dict(r or {}); reasons=[]
        fp=str(r.get("verified_staging_fingerprint") or ""); m=dict(r); m.pop("verified_staging_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("verified_staging_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("verified_staging_fingerprint_mismatch")
        paths=list(r.get("staged_paths") or []); hashes=dict(r.get("staged_hashes") or {})
        if int(r.get("staged_file_count") or 0)!=len(paths): reasons.append("staged_file_count_mismatch")
        if set(paths)!=set(hashes): reasons.append("staged_hash_map_mismatch")
        for k in ("index_clean_before_staging_verified","tracked_working_tree_clean_before_staging_verified","untracked_path_set_reverified","authorized_hashes_reverified","exact_path_set_staged","staged_blob_hashes_verified","no_unexpected_untracked_after_staging","staging_performed","commit_preparation_permitted_next","repository_action_performed"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("network_action_performed","project_command_executed","commit_created","push_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
