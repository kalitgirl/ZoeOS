from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,os,tempfile

class VerifiedGuardedCreateOnlyWriterError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()

class VerifiedGuardedCreateOnlyWriter:
    @staticmethod
    def _verify_receipt(r):
        r=dict(r or {}); reasons=[]
        fp=str(r.get("execution_verification_fingerprint") or "")
        m=dict(r); m.pop("execution_verification_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("receipt_schema_version")
        if len(fp)!=64: reasons.append("execution_verification_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("execution_verification_fingerprint_mismatch")
        files=list(r.get("exact_files") or [])
        if int(r.get("exact_file_count") or 0)!=len(files): reasons.append("exact_file_count_mismatch")
        if not files: reasons.append("exact_files_required")
        if not r.get("required_tests"): reasons.append("required_tests_missing")
        if not str(r.get("rollback_plan") or "").strip(): reasons.append("rollback_plan_missing")
        for k in ("exact_path_set_verified","all_targets_absent","all_content_hashes_match","repository_boundary_verified","guarded_writer_permitted_next","verification_only"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("network_action_performed","repository_action_performed","project_command_executed","file_write_performed","code_modified"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _resolve(repo,path):
        target=(repo/path).resolve()
        try: target.relative_to(repo)
        except ValueError as exc: raise VerifiedGuardedCreateOnlyWriterError("target_escapes_repository") from exc
        return target

    @staticmethod
    def _atomic_create(target,content):
        target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists(): raise VerifiedGuardedCreateOnlyWriterError("target_already_exists")
        fd,tmp_name=tempfile.mkstemp(prefix=".zoeos-guarded-write-",dir=str(target.parent))
        tmp=Path(tmp_name)
        try:
            with os.fdopen(fd,"wb") as fh:
                fh.write(content.encode()); fh.flush(); os.fsync(fh.fileno())
            if target.exists(): raise VerifiedGuardedCreateOnlyWriterError("target_appeared_before_write")
            os.replace(tmp,target)
        finally:
            if tmp.exists(): tmp.unlink()

    def write(self,receipt,repository,intended_contents,*,component_version,fail_after_writes=None):
        r=dict(receipt or {}); reasons=list(self._verify_receipt(r))
        repo=Path(repository).expanduser().resolve()
        if not repo.is_dir(): reasons.append("repository_directory_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        contents=dict(intended_contents or {})
        planned=list(r.get("exact_files") or [])
        paths=[str(x.get("path") or "") for x in planned]
        if set(contents)!=set(paths): reasons.append("intended_content_path_set_mismatch")
        preflight=[]
        for row in planned:
            path=str(row.get("path") or "")
            if row.get("operation")!="create": reasons.append("only_create_operation_allowed")
            try: target=self._resolve(repo,path)
            except VerifiedGuardedCreateOnlyWriterError as exc:
                reasons.append(str(exc)); continue
            if target.exists(): reasons.append("target_already_exists")
            content=contents.get(path)
            if not isinstance(content,str): reasons.append("intended_content_must_be_text"); content=""
            expected=str(row.get("sha256") or "")
            if _h(content.encode())!=expected: reasons.append("intended_content_hash_mismatch")
            preflight.append((path,target,content,expected))
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise VerifiedGuardedCreateOnlyWriterError("|".join(reasons))

        created=[]
        try:
            for i,(path,target,content,expected) in enumerate(sorted(preflight),1):
                if target.exists(): raise VerifiedGuardedCreateOnlyWriterError("target_appeared_before_write")
                if _h(content.encode())!=expected: raise VerifiedGuardedCreateOnlyWriterError("content_hash_drift_before_write")
                self._atomic_create(target,content)
                if _h(target.read_bytes())!=expected: raise VerifiedGuardedCreateOnlyWriterError("post_write_hash_mismatch")
                created.append((path,target,expected))
                if fail_after_writes is not None and i>=int(fail_after_writes):
                    raise VerifiedGuardedCreateOnlyWriterError("injected_write_failure")
        except Exception:
            for _,target,_ in reversed(created):
                if target.exists(): target.unlink()
            raise

        out={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_verified_guarded_create_only_write_receipt","source_execution_verification_fingerprint":r["execution_verification_fingerprint"],"candidate_id":str(r["candidate_id"]),"written_file_count":len(created),"written_files":[{"path":p,"operation":"create","sha256":h,"post_write_hash_verified":True} for p,_,h in created],"exact_path_set_written":True,"pre_write_target_absence_reverified":True,"pre_write_content_hashes_reverified":True,"post_write_content_hashes_verified":True,"rollback_on_partial_failure_enabled":True,"required_tests":list(r["required_tests"]),"rollback_plan":str(r["rollback_plan"]),"file_write_performed":True,"staging_permitted_next":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"staging_performed":False,"commit_created":False,"push_performed":False}
        out["guarded_write_fingerprint"]=_h(_c(out))
        return out

    @staticmethod
    def verify_write_receipt(r):
        r=dict(r or {}); reasons=[]
        fp=str(r.get("guarded_write_fingerprint") or ""); m=dict(r); m.pop("guarded_write_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("guarded_write_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("guarded_write_fingerprint_mismatch")
        files=list(r.get("written_files") or [])
        if int(r.get("written_file_count") or 0)!=len(files): reasons.append("written_file_count_mismatch")
        if not files: reasons.append("written_files_required")
        for k in ("exact_path_set_written","pre_write_target_absence_reverified","pre_write_content_hashes_reverified","post_write_content_hashes_verified","rollback_on_partial_failure_enabled","file_write_performed","staging_permitted_next"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("network_action_performed","repository_action_performed","project_command_executed","staging_performed","commit_created","push_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
