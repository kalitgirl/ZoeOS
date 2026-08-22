from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,subprocess

class VerifiedStagingPreparationVerifierError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()

class VerifiedStagingPreparationVerifier:
    @staticmethod
    def _verify_receipt(r):
        r=dict(r or {}); reasons=[]
        fp=str(r.get("guarded_write_fingerprint") or ""); m=dict(r); m.pop("guarded_write_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("write_receipt_schema_version")
        if len(fp)!=64: reasons.append("guarded_write_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("guarded_write_fingerprint_mismatch")
        files=list(r.get("written_files") or [])
        if int(r.get("written_file_count") or 0)!=len(files): reasons.append("written_file_count_mismatch")
        if not files: reasons.append("written_files_required")
        if not r.get("required_tests"): reasons.append("required_tests_missing")
        if not str(r.get("rollback_plan") or "").strip(): reasons.append("rollback_plan_missing")
        for k in ("exact_path_set_written","pre_write_target_absence_reverified","pre_write_content_hashes_reverified","post_write_content_hashes_verified","rollback_on_partial_failure_enabled","file_write_performed","staging_permitted_next"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("network_action_performed","repository_action_performed","project_command_executed","staging_performed","commit_created","push_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _git(repo,*args):
        p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True)
        if p.returncode:
            raise VerifiedStagingPreparationVerifierError("git_command_failed:"+ " ".join(args)+":"+p.stderr.strip())
        return p.stdout

    @staticmethod
    def _resolve(repo,path):
        target=(repo/path).resolve()
        try: target.relative_to(repo)
        except ValueError as exc: raise VerifiedStagingPreparationVerifierError("target_escapes_repository") from exc
        return target

    def verify(self,write_receipt,repository,*,component_version):
        r=dict(write_receipt or {}); reasons=list(self._verify_receipt(r)); repo=Path(repository).expanduser().resolve()
        if not repo.is_dir(): reasons.append("repository_directory_required")
        if not (repo/".git").exists(): reasons.append("git_repository_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise VerifiedStagingPreparationVerifierError("|".join(reasons))

        if self._git(repo,"diff","--cached","--name-only").strip(): raise VerifiedStagingPreparationVerifierError("index_must_be_clean")
        if self._git(repo,"diff","--name-only").strip(): raise VerifiedStagingPreparationVerifierError("tracked_working_tree_must_be_clean")

        expected={str(x["path"]):str(x["sha256"]) for x in r["written_files"]}
        untracked=[x.strip() for x in self._git(repo,"ls-files","--others","--exclude-standard").splitlines() if x.strip()]
        if set(untracked)!=set(expected): raise VerifiedStagingPreparationVerifierError("untracked_path_set_mismatch")

        observed=[]
        for path,expected_hash in sorted(expected.items()):
            target=self._resolve(repo,path)
            if not target.is_file(): raise VerifiedStagingPreparationVerifierError("written_target_missing")
            actual=_h(target.read_bytes())
            if actual!=expected_hash: raise VerifiedStagingPreparationVerifierError("written_target_hash_mismatch")
            observed.append({"path":path,"sha256":actual,"status":"untracked"})

        a={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_verified_staging_preparation_authorization","source_guarded_write_fingerprint":r["guarded_write_fingerprint"],"candidate_id":str(r["candidate_id"]),"exact_file_count":len(observed),"exact_files":observed,"index_clean_verified":True,"tracked_working_tree_clean_verified":True,"untracked_path_set_exact":True,"written_hashes_reverified":True,"required_tests":list(r["required_tests"]),"rollback_plan":str(r["rollback_plan"]),"staging_authorized_next":True,"authorization_only":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"staging_performed":False,"commit_created":False,"push_performed":False}
        a["staging_preparation_fingerprint"]=_h(_c(a)); return a

    @staticmethod
    def verify_authorization(a):
        a=dict(a or {}); reasons=[]
        fp=str(a.get("staging_preparation_fingerprint") or ""); m=dict(a); m.pop("staging_preparation_fingerprint",None)
        if a.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("staging_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("staging_preparation_fingerprint_mismatch")
        files=list(a.get("exact_files") or [])
        if int(a.get("exact_file_count") or 0)!=len(files): reasons.append("exact_file_count_mismatch")
        if not files: reasons.append("exact_files_required")
        for k in ("index_clean_verified","tracked_working_tree_clean_verified","untracked_path_set_exact","written_hashes_reverified","staging_authorized_next","authorization_only"):
            if a.get(k) is not True: reasons.append(k+"_required")
        for k in ("network_action_performed","repository_action_performed","project_command_executed","staging_performed","commit_created","push_performed"):
            if a.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
