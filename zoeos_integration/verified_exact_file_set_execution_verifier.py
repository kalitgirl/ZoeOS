from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib, json

class VerifiedExactFileSetExecutionVerifierError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)

def _canonical(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _sha256(v): return hashlib.sha256(v).hexdigest()

class VerifiedExactFileSetExecutionVerifier:
    @staticmethod
    def _verify_plan(plan):
        p=dict(plan or {}); reasons=[]
        fp=str(p.get("execution_preparation_fingerprint") or "")
        material=dict(p); material.pop("execution_preparation_fingerprint",None)
        if p.get("schema_version") != 1: reasons.append("plan_schema_version")
        if len(fp) != 64: reasons.append("execution_preparation_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp: reasons.append("execution_preparation_fingerprint_mismatch")
        files=list(p.get("exact_files") or [])
        if int(p.get("exact_file_count") or 0) != len(files): reasons.append("exact_file_count_mismatch")
        if not files: reasons.append("exact_files_required")
        if not p.get("required_tests"): reasons.append("required_tests_missing")
        if not str(p.get("rollback_plan") or "").strip(): reasons.append("rollback_plan_missing")
        for row in files:
            if row.get("operation") != "create": reasons.append("only_create_operation_allowed")
            if len(str(row.get("sha256") or "")) != 64: reasons.append("file_sha256_required")
        for key in ("create_only","protected_paths_excluded","execution_requires_hash_reverification","execution_requires_clean_target_scope","execution_requires_independent_executor","preparation_only"):
            if p.get(key) is not True: reasons.append(key+"_required")
        for key in ("network_action_performed","repository_action_performed","project_command_executed","code_modified"):
            if p.get(key) is not False: reasons.append(key+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _resolve_target(repo: Path, relative_path: str) -> Path:
        target=(repo/relative_path).resolve()
        try: target.relative_to(repo)
        except ValueError as exc: raise VerifiedExactFileSetExecutionVerifierError("target_escapes_repository") from exc
        return target

    def verify_execution_scope(self, plan, repository, intended_contents, *, component_version):
        p=dict(plan or {}); reasons=list(self._verify_plan(p)); repo=Path(repository).expanduser().resolve()
        if not repo.is_dir(): reasons.append("repository_directory_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        contents=dict(intended_contents or {}); planned=list(p.get("exact_files") or []); planned_paths=[str(x.get("path") or "") for x in planned]
        if set(contents) != set(planned_paths): reasons.append("intended_content_path_set_mismatch")
        observed=[]
        for row in planned:
            path=str(row.get("path") or "")
            if row.get("operation") != "create": reasons.append("only_create_operation_allowed")
            try: target=self._resolve_target(repo,path)
            except VerifiedExactFileSetExecutionVerifierError as exc: reasons.append(str(exc)); continue
            if target.exists(): reasons.append("target_already_exists")
            content=contents.get(path)
            if not isinstance(content,str): reasons.append("intended_content_must_be_text"); content=""
            actual=_sha256(content.encode("utf-8"))
            if actual != str(row.get("sha256") or ""): reasons.append("intended_content_hash_mismatch")
            observed.append({"path":path,"operation":"create","sha256":actual,"target_absent":not target.exists()})
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise VerifiedExactFileSetExecutionVerifierError("|".join(reasons))
        observed=sorted(observed,key=lambda x:x["path"])
        receipt={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_verified_exact_file_set_execution_verification","source_execution_preparation_fingerprint":p["execution_preparation_fingerprint"],"candidate_id":str(p["candidate_id"]),"exact_file_count":len(observed),"exact_files":observed,"exact_path_set_verified":True,"all_targets_absent":True,"all_content_hashes_match":True,"repository_boundary_verified":True,"required_tests":list(p["required_tests"]),"rollback_plan":str(p["rollback_plan"]),"guarded_writer_permitted_next":True,"verification_only":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"file_write_performed":False,"code_modified":False}
        receipt["execution_verification_fingerprint"]=_sha256(_canonical(receipt))
        return receipt

    @staticmethod
    def verify_receipt(receipt):
        r=dict(receipt or {}); reasons=[]
        fp=str(r.get("execution_verification_fingerprint") or ""); material=dict(r); material.pop("execution_verification_fingerprint",None)
        if r.get("schema_version") != 1: reasons.append("schema_version")
        if len(fp) != 64: reasons.append("execution_verification_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp: reasons.append("execution_verification_fingerprint_mismatch")
        files=list(r.get("exact_files") or [])
        if int(r.get("exact_file_count") or 0) != len(files): reasons.append("exact_file_count_mismatch")
        if not files: reasons.append("exact_files_required")
        for key in ("exact_path_set_verified","all_targets_absent","all_content_hashes_match","repository_boundary_verified","guarded_writer_permitted_next","verification_only"):
            if r.get(key) is not True: reasons.append(key+"_required")
        for key in ("network_action_performed","repository_action_performed","project_command_executed","file_write_performed","code_modified"):
            if r.get(key) is not False: reasons.append(key+"_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
