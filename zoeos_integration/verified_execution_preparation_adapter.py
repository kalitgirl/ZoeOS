from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import PurePosixPath
import hashlib,json
class Error(ValueError): pass
@dataclass(frozen=True)
class Verification:
 ok:bool; reasons:tuple[str,...]=()
 def to_dict(self): return asdict(self)
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def h(v): return hashlib.sha256(v).hexdigest()
class VerifiedExecutionPreparationAdapter:
 PROTECTED=(".git/",".github/workflows/","ZoeOS_Character/","ZoeOS/Character/","canonical/")
 @staticmethod
 def _verify_decision(d):
  d=dict(d or {}); reasons=[]; fp=str(d.get("proposal_validation_fingerprint") or ""); m=dict(d); m.pop("proposal_validation_fingerprint",None)
  if d.get("schema_version")!=1: reasons.append("validation_schema_version")
  if len(fp)!=64: reasons.append("proposal_validation_fingerprint_missing")
  elif h(c(m))!=fp: reasons.append("proposal_validation_fingerprint_mismatch")
  for k in ("protected_invariants_verified","tests_verified_present","rollback_verified_present","risk_threshold_verified","quality_thresholds_verified","execution_preparation_permitted_next","validation_only"):
   if d.get(k) is not True: reasons.append(k+"_required")
  for k in ("network_action_performed","repository_action_performed","project_command_executed","code_modified"):
   if d.get(k) is not False: reasons.append(k+"_must_be_false")
  if not d.get("required_tests"): reasons.append("required_tests_missing")
  if not str(d.get("rollback_plan") or "").strip(): reasons.append("rollback_plan_missing")
  return tuple(dict.fromkeys(reasons))
 @classmethod
 def _path(cls,v):
  p=str(v or "").strip().replace("\\","/"); reasons=[]
  if not p: return p,["path_required"]
  q=PurePosixPath(p)
  if q.is_absolute() or ".." in q.parts: reasons.append("path_must_be_repository_relative")
  if any(p==x.rstrip("/") or p.startswith(x) for x in cls.PROTECTED): reasons.append("protected_path_forbidden")
  return p,reasons
 def prepare(self,decision,intended_files,*,component_version):
  d=dict(decision or {}); rows=[dict(x or {}) for x in (intended_files or [])]; reasons=list(self._verify_decision(d))
  if not rows: reasons.append("intended_files_required")
  if len(rows)>32: reasons.append("intended_file_count_too_large")
  if not str(component_version or "").strip(): reasons.append("component_version_required")
  seen=set(); files=[]
  for row in rows:
   p,rs=self._path(row.get("path")); reasons.extend(rs)
   if p in seen: reasons.append("duplicate_intended_path")
   seen.add(p)
   if str(row.get("operation") or "create")!="create": reasons.append("only_create_operation_allowed")
   content=row.get("content")
   if not isinstance(content,str): reasons.append("content_must_be_text"); content=""
   b=content.encode(); files.append({"path":p,"operation":"create","sha256":h(b),"byte_count":len(b)})
  reasons=tuple(dict.fromkeys(reasons))
  if reasons: raise Error("|".join(reasons))
  files=sorted(files,key=lambda x:x["path"])
  out={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_verified_execution_preparation_plan","source_proposal_validation_fingerprint":d["proposal_validation_fingerprint"],"candidate_id":str(d["candidate_id"]),"exact_file_count":len(files),"exact_files":files,"create_only":True,"protected_paths_excluded":True,"required_tests":list(d["required_tests"]),"rollback_plan":str(d["rollback_plan"]),"execution_requires_hash_reverification":True,"execution_requires_clean_target_scope":True,"execution_requires_independent_executor":True,"preparation_only":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"code_modified":False}
  out["execution_preparation_fingerprint"]=h(c(out)); return out
 @staticmethod
 def verify(p):
  p=dict(p or {}); reasons=[]; fp=str(p.get("execution_preparation_fingerprint") or ""); m=dict(p); m.pop("execution_preparation_fingerprint",None)
  if p.get("schema_version")!=1: reasons.append("schema_version")
  if len(fp)!=64: reasons.append("execution_preparation_fingerprint_missing")
  elif h(c(m))!=fp: reasons.append("execution_preparation_fingerprint_mismatch")
  files=list(p.get("exact_files") or [])
  if int(p.get("exact_file_count") or 0)!=len(files): reasons.append("exact_file_count_mismatch")
  if not files: reasons.append("exact_files_required")
  for k in ("create_only","protected_paths_excluded","execution_requires_hash_reverification","execution_requires_clean_target_scope","execution_requires_independent_executor","preparation_only"):
   if p.get(k) is not True: reasons.append(k+"_required")
  for k in ("network_action_performed","repository_action_performed","project_command_executed","code_modified"):
   if p.get(k) is not False: reasons.append(k+"_must_be_false")
  return Verification(not reasons,tuple(dict.fromkeys(reasons)))
