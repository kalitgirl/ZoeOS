from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import PurePosixPath
import hashlib,json
class EvolutionExecutionPreparationAdapterError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class EvolutionExecutionPreparationAdapter:
    PROTECTED_PREFIXES=(".git/",".github/workflows/","ZoeOS_Character/","ZoeOS/Character/","canonical/")
    @staticmethod
    def _verify_decision(d):
        d=dict(d or {}); reasons=[]; fp=str(d.get("proposal_validation_fingerprint") or ""); m=dict(d); m.pop("proposal_validation_fingerprint",None)
        if d.get("schema_version")!=1: reasons.append("validation_schema_version")
        if len(fp)!=64: reasons.append("validation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("validation_fingerprint_mismatch")
        for k in ("protected_invariants_verified","tests_verified_present","rollback_verified_present","risk_threshold_verified","quality_thresholds_verified","execution_preparation_permitted_next","validation_only"):
            if d.get(k) is not True: reasons.append(k+"_required")
        for k in ("repository_action_performed","code_modified","project_command_executed","branch_created","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if d.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    @classmethod
    def _path(cls,path):
        p=str(path or "").strip().replace("\\","/"); reasons=[]
        if not p: return p,["path_required"]
        q=PurePosixPath(p)
        if q.is_absolute() or ".." in q.parts: reasons.append("path_must_be_repository_relative")
        for prefix in cls.PROTECTED_PREFIXES:
            if p==prefix.rstrip("/") or p.startswith(prefix): reasons.append("protected_path_forbidden")
        return p,reasons
    def prepare(self,decision,intended_files,*,component_version):
        d=dict(decision or {}); rows=[dict(x or {}) for x in (intended_files or [])]; reasons=list(self._verify_decision(d))
        if not rows: reasons.append("intended_files_required")
        if len(rows)>32: reasons.append("intended_file_count_too_large")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        seen=set(); files=[]
        for row in rows:
            path,rs=self._path(row.get("path")); reasons.extend(rs)
            if path in seen: reasons.append("duplicate_intended_path")
            seen.add(path)
            if str(row.get("operation") or "create")!="create": reasons.append("only_create_operation_allowed")
            content=row.get("content")
            if not isinstance(content,str): reasons.append("content_must_be_text"); content=""
            b=content.encode()
            files.append({"path":path,"operation":"create","sha256":_h(b),"byte_count":len(b)})
        tests=[str(x).strip() for x in (d.get("required_tests") or []) if str(x).strip()]
        rollback=str(d.get("rollback_plan") or "").strip()
        if not tests: reasons.append("decision_required_tests_missing")
        if not rollback: reasons.append("decision_rollback_plan_missing")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise EvolutionExecutionPreparationAdapterError("|".join(reasons))
        files=sorted(files,key=lambda x:x["path"])
        p={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_evolution_execution_preparation_plan","proposal_validation_fingerprint":d["proposal_validation_fingerprint"],"candidate_id":str(d["candidate_id"]),"exact_file_count":len(files),"exact_files":files,"create_only":True,"protected_paths_excluded":True,"required_tests":tests,"rollback_plan":rollback,"execution_requires_hash_reverification":True,"execution_requires_clean_target_scope":True,"execution_requires_independent_executor":True,"preparation_only":True,"repository_action_performed":False,"code_modified":False,"project_command_executed":False,"branch_created":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
        p["execution_preparation_fingerprint"]=_h(_c(p)); return p
    @staticmethod
    def verify(p):
        p=dict(p or {}); reasons=[]; fp=str(p.get("execution_preparation_fingerprint") or ""); m=dict(p); m.pop("execution_preparation_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("execution_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("execution_preparation_fingerprint_mismatch")
        files=list(p.get("exact_files") or [])
        if int(p.get("exact_file_count") or 0)!=len(files): reasons.append("exact_file_count_mismatch")
        if not files: reasons.append("exact_files_required")
        for row in files:
            if row.get("operation")!="create": reasons.append("only_create_operation_allowed")
            if len(str(row.get("sha256") or ""))!=64: reasons.append("file_sha256_required")
        for k in ("create_only","protected_paths_excluded","execution_requires_hash_reverification","execution_requires_clean_target_scope","execution_requires_independent_executor","preparation_only"):
            if p.get(k) is not True: reasons.append(k+"_required")
        for k in ("repository_action_performed","code_modified","project_command_executed","branch_created","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if p.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
