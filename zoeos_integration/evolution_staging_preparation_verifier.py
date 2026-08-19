from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,subprocess
class EvolutionStagingPreparationVerifierError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class EvolutionStagingPreparationVerifier:
    @staticmethod
    def _verify_write_receipt(r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("guarded_write_fingerprint") or ""); m=dict(r); m.pop("guarded_write_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("write_receipt_schema_version")
        if len(fp)!=64: reasons.append("guarded_write_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("guarded_write_fingerprint_mismatch")
        files=list(r.get("written_files") or [])
        if int(r.get("written_file_count") or 0)!=len(files): reasons.append("written_file_count_mismatch")
        if not files: reasons.append("written_files_required")
        for k in ("exact_path_set_written","pre_write_target_absence_reverified","pre_write_content_hashes_reverified","post_write_content_hashes_verified","rollback_on_partial_failure_enabled","file_write_performed","staging_permitted_next"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("repository_action_performed","project_command_executed","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    @staticmethod
    def _git(repo,*args):
        p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True,check=False)
        if p.returncode!=0: raise EvolutionStagingPreparationVerifierError("git_command_failed:"+" ".join(args)+":"+p.stderr.strip())
        return p.stdout
    @staticmethod
    def _resolve(repo,path):
        target=(repo/path).resolve()
        try: target.relative_to(repo)
        except ValueError as exc: raise EvolutionStagingPreparationVerifierError("target_escapes_repository") from exc
        return target
    def verify(self,receipt,repository,*,component_version):
        r=dict(receipt or {}); reasons=list(self._verify_write_receipt(r)); repo=Path(repository).expanduser().resolve()
        if not repo.is_dir(): reasons.append("repository_directory_required")
        if not (repo/".git").exists(): reasons.append("git_repository_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise EvolutionStagingPreparationVerifierError("|".join(reasons))
        if self._git(repo,"diff","--cached","--name-only").strip(): raise EvolutionStagingPreparationVerifierError("index_must_be_clean")
        tracked=[x.strip() for x in self._git(repo,"diff","--name-only").splitlines() if x.strip()]
        if tracked: raise EvolutionStagingPreparationVerifierError("tracked_working_tree_must_be_clean")
        expected={row["path"]:row["sha256"] for row in r["written_files"]}
        untracked=[x.strip() for x in self._git(repo,"ls-files","--others","--exclude-standard").splitlines() if x.strip()]
        if set(untracked)!=set(expected): raise EvolutionStagingPreparationVerifierError("untracked_path_set_mismatch")
        observed={}
        for path,eh in sorted(expected.items()):
            target=self._resolve(repo,path)
            if not target.is_file(): raise EvolutionStagingPreparationVerifierError("written_target_missing")
            ah=_h(target.read_bytes())
            if ah!=eh: raise EvolutionStagingPreparationVerifierError("written_target_hash_mismatch")
            observed[path]=ah
        a={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_evolution_staging_preparation_authorization","guarded_write_fingerprint":r["guarded_write_fingerprint"],"candidate_id":str(r["candidate_id"]),"exact_file_count":len(expected),"exact_files":[{"path":p,"sha256":observed[p],"status":"untracked"} for p in sorted(observed)],"index_clean_verified":True,"tracked_working_tree_clean_verified":True,"untracked_path_set_exact":True,"written_hashes_reverified":True,"required_tests":list(r.get("required_tests") or []),"rollback_plan":str(r.get("rollback_plan") or ""),"staging_authorized_next":True,"authorization_only":True,"repository_action_performed":False,"project_command_executed":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
        a["staging_preparation_fingerprint"]=_h(_c(a)); return a
    @staticmethod
    def verify_authorization(a):
        a=dict(a or {}); reasons=[]; fp=str(a.get("staging_preparation_fingerprint") or ""); m=dict(a); m.pop("staging_preparation_fingerprint",None)
        if a.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("staging_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("staging_preparation_fingerprint_mismatch")
        files=list(a.get("exact_files") or [])
        if int(a.get("exact_file_count") or 0)!=len(files): reasons.append("exact_file_count_mismatch")
        for k in ("index_clean_verified","tracked_working_tree_clean_verified","untracked_path_set_exact","written_hashes_reverified","staging_authorized_next","authorization_only"):
            if a.get(k) is not True: reasons.append(k+"_required")
        for k in ("repository_action_performed","project_command_executed","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if a.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
