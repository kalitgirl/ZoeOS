from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,subprocess
class ReadinessOnlyLocalCommitExecutorError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class ReadinessOnlyLocalCommitExecutor:
    @staticmethod
    def _verify_readiness(d):
        d=dict(d or {}); reasons=[]
        fp=str(d.get("commit_execution_readiness_fingerprint") or ""); m=dict(d); m.pop("commit_execution_readiness_fingerprint",None)
        if d.get("schema_version")!=1: reasons.append("readiness_schema_version")
        if len(fp)!=64: reasons.append("commit_execution_readiness_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("commit_execution_readiness_fingerprint_mismatch")
        paths=list(d.get("exact_staged_paths") or []); hashes=dict(d.get("exact_staged_hashes") or {})
        if int(d.get("exact_staged_file_count") or 0)!=len(paths): reasons.append("exact_staged_file_count_mismatch")
        if not paths: reasons.append("exact_staged_paths_required")
        if set(paths)!=set(hashes): reasons.append("exact_staged_hash_map_mismatch")
        evidence=list(d.get("verified_test_evidence") or [])
        if int(d.get("verified_test_count") or 0)!=len(evidence): reasons.append("verified_test_count_mismatch")
        if not evidence: reasons.append("verified_test_evidence_required")
        seen=set()
        for row in evidence:
            name=str(row.get("test_name") or "")
            if not name: reasons.append("test_name_required")
            if name in seen: reasons.append("duplicate_test_evidence")
            seen.add(name)
            if row.get("status")!="completed": reasons.append("test_not_completed")
            if row.get("conclusion")!="success": reasons.append("test_not_successful")
            if len(str(row.get("evidence_sha256") or ""))!=64: reasons.append("test_evidence_sha256_required")
        if not str(d.get("rollback_plan") or "").strip(): reasons.append("rollback_plan_missing")
        if d.get("commit_scope")!="local_only": reasons.append("commit_scope_must_be_local_only")
        for k in ("required_test_set_exact","all_required_tests_completed","all_required_tests_successful","all_test_evidence_hashes_valid","local_commit_execution_permitted_next","readiness_only"):
            if d.get(k) is not True: reasons.append(k+"_required")
        for k in ("network_action_performed","repository_action_performed","project_command_executed","code_modified","commit_created","push_performed","merge_performed","promotion_performed"):
            if d.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    @staticmethod
    def _git(repo,*args,binary=False):
        p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=not binary)
        if p.returncode:
            err=p.stderr.decode(errors="replace") if binary else p.stderr
            raise ReadinessOnlyLocalCommitExecutorError("git_command_failed:"+" ".join(args)+":"+err.strip())
        return p.stdout
    @classmethod
    def _staged(cls,repo):
        paths=[x.strip() for x in cls._git(repo,"diff","--cached","--name-only","--diff-filter=A").splitlines() if x.strip()]
        return sorted(paths),{p:_h(cls._git(repo,"show",f":{p}",binary=True)) for p in paths}
    @classmethod
    def _committed(cls,repo,sha):
        paths=[x.strip() for x in cls._git(repo,"diff-tree","--no-commit-id","--name-only","-r","--diff-filter=A",sha).splitlines() if x.strip()]
        return sorted(paths),{p:_h(cls._git(repo,"show",f"{sha}:{p}",binary=True)) for p in paths}
    def execute(self,readiness,repository,*,commit_message,component_version):
        d=dict(readiness or {}); reasons=list(self._verify_readiness(d)); repo=Path(repository).expanduser().resolve()
        if not repo.is_dir(): reasons.append("repository_directory_required")
        if not (repo/".git").exists(): reasons.append("git_repository_required")
        if not str(commit_message or "").strip(): reasons.append("commit_message_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise ReadinessOnlyLocalCommitExecutorError("|".join(reasons))
        exp_paths=sorted(d["exact_staged_paths"]); exp_hashes=dict(d["exact_staged_hashes"]); paths,hashes=self._staged(repo)
        if paths!=exp_paths: raise ReadinessOnlyLocalCommitExecutorError("staged_path_set_mismatch")
        if hashes!=exp_hashes: raise ReadinessOnlyLocalCommitExecutorError("staged_blob_hash_mismatch")
        if self._git(repo,"diff","--name-only").strip(): raise ReadinessOnlyLocalCommitExecutorError("unstaged_tracked_drift_rejected")
        if self._git(repo,"ls-files","--others","--exclude-standard").strip(): raise ReadinessOnlyLocalCommitExecutorError("unexpected_untracked_files_rejected")
        before=self._git(repo,"rev-parse","HEAD").strip(); self._git(repo,"commit","-m",str(commit_message)); after=self._git(repo,"rev-parse","HEAD").strip()
        if after==before: raise ReadinessOnlyLocalCommitExecutorError("commit_head_did_not_advance")
        if self._git(repo,"rev-parse",f"{after}^").strip()!=before: raise ReadinessOnlyLocalCommitExecutorError("commit_parent_mismatch")
        cpaths,chashes=self._committed(repo,after)
        if cpaths!=exp_paths: raise ReadinessOnlyLocalCommitExecutorError("committed_path_set_mismatch")
        if chashes!=exp_hashes: raise ReadinessOnlyLocalCommitExecutorError("committed_blob_hash_mismatch")
        if self._git(repo,"diff","--cached","--name-only").strip() or self._git(repo,"diff","--name-only").strip() or self._git(repo,"ls-files","--others","--exclude-standard").strip(): raise ReadinessOnlyLocalCommitExecutorError("repository_not_clean_after_commit")
        r={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_readiness_only_local_commit_receipt","source_commit_execution_readiness_fingerprint":d["commit_execution_readiness_fingerprint"],"candidate_id":str(d["candidate_id"]),"previous_head":before,"commit_sha":after,"commit_message":str(commit_message),"committed_file_count":len(cpaths),"committed_paths":cpaths,"committed_hashes":chashes,"verified_test_count":int(d["verified_test_count"]),"verified_test_evidence":list(d["verified_test_evidence"]),"test_evidence_required_for_commit":True,"readiness_only_path_enforced":True,"commit_parent_verified":True,"committed_path_set_verified":True,"committed_blob_hashes_verified":True,"clean_repository_after_commit_verified":True,"commit_scope":"local_only","commit_created":True,"push_preparation_permitted_next":True,"repository_action_performed":True,"network_action_performed":False,"project_command_executed":False,"push_performed":False,"force_push_used":False,"merge_performed":False,"promotion_performed":False}
        r["readiness_only_commit_fingerprint"]=_h(_c(r)); return r
    @staticmethod
    def verify_receipt(r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("readiness_only_commit_fingerprint") or ""); m=dict(r); m.pop("readiness_only_commit_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("readiness_only_commit_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("readiness_only_commit_fingerprint_mismatch")
        if r.get("commit_scope")!="local_only": reasons.append("commit_scope_must_be_local_only")
        for k in ("test_evidence_required_for_commit","readiness_only_path_enforced","commit_parent_verified","committed_path_set_verified","committed_blob_hashes_verified","clean_repository_after_commit_verified","commit_created","push_preparation_permitted_next","repository_action_performed"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("network_action_performed","project_command_executed","push_performed","force_push_used","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
