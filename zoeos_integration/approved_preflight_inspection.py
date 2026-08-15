from pathlib import Path
from dataclasses import dataclass,asdict
import hashlib,json
from .review_bound_regression_draft_preflight import ReviewBoundRegressionDraftPreflight
class ApprovedPreflightInspectionError(ValueError): pass
@dataclass(frozen=True)
class Verification:
 ok:bool; reasons:tuple[str,...]=()
 def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _s(v): return hashlib.sha256(v).hexdigest()
class ApprovedPreflightInspection:
 @staticmethod
 def _rel(x):
  p=Path(str(x))
  if p.is_absolute() or ".." in p.parts: raise ApprovedPreflightInspectionError("inspection_path_escape")
  q=p.as_posix()
  if not q or q==".": raise ApprovedPreflightInspectionError("inspection_path_invalid")
  return q
 @staticmethod
 def _snapshot_reasons(s):
  s=dict(s or {}); r=[]; fp=str(s.get("snapshot_fingerprint") or ""); m=dict(s); m.pop("snapshot_fingerprint",None)
  if s.get("schema_version")!=1:r.append("snapshot_schema_version")
  if len(fp)!=64:r.append("snapshot_fingerprint_missing")
  elif _s(_c(m))!=fp:r.append("snapshot_fingerprint_mismatch")
  if not str(s.get("baseline_commit") or "").strip():r.append("baseline_commit_required")
  if not isinstance(s.get("present_files"),list):r.append("present_files_list_required")
  if not isinstance(s.get("registered_test_ids"),list):r.append("registered_test_ids_list_required")
  if s.get("commands_executed") is not False:r.append("commands_executed_must_be_false")
  if s.get("files_modified") is not False:r.append("files_modified_must_be_false")
  return tuple(dict.fromkeys(r))
 def build(self,binding,snapshot,*,expected_baseline_commit,component_version):
  b=dict(binding or {}); s=dict(snapshot or {}); r=list(ReviewBoundRegressionDraftPreflight.verify(b).reasons)+list(self._snapshot_reasons(s))
  if b.get("decision")!="approved":r.append("review_decision_must_be_approved")
  if b.get("approved_for_preflight_preparation") is not True:r.append("preflight_preparation_approval_required")
  exp=str(expected_baseline_commit or "").strip(); obs=str(s.get("baseline_commit") or "").strip()
  if not exp:r.append("expected_baseline_commit_required")
  elif exp!=obs:r.append("baseline_commit_mismatch")
  files=tuple(sorted(dict.fromkeys(self._rel(x) for x in (b.get("touched_files") or []))))
  present=set(self._rel(x) for x in (s.get("present_files") or [])); missing_files=tuple(x for x in files if x not in present)
  tests=tuple(sorted(dict.fromkeys(str(x).strip() for x in (b.get("required_test_ids") or []) if str(x).strip())))
  registered=set(str(x).strip() for x in (s.get("registered_test_ids") or []) if str(x).strip()); missing_tests=tuple(x for x in tests if x not in registered)
  if not str(component_version or "").strip():r.append("component_version_required")
  r=tuple(dict.fromkeys(r))
  if r: raise ApprovedPreflightInspectionError("|".join(r))
  ready=not missing_files and not missing_tests
  out={"schema_version":1,"component_version":str(component_version),"preflight_review_fingerprint":b["preflight_review_fingerprint"],"draft_recipe_fingerprint":b["draft_recipe_fingerprint"],"approval_fingerprint":b["approval_fingerprint"],"trusted_scope_catalog_fingerprint":b["trusted_scope_catalog_fingerprint"],"project_snapshot_fingerprint":s["snapshot_fingerprint"],"expected_baseline_commit":exp,"observed_baseline_commit":obs,"required_files":list(files),"missing_files":list(missing_files),"required_test_ids":list(tests),"missing_test_ids":list(missing_tests),"scope_ready_for_separate_preflight_review":ready,"inspection_only":True,"commands_executed":False,"files_modified":False,"review_required_before_any_code_change":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
  out["inspection_fingerprint"]=_s(_c(out)); return out
 @staticmethod
 def verify(o):
  o=dict(o or {}); r=[]; fp=str(o.get("inspection_fingerprint") or ""); m=dict(o); m.pop("inspection_fingerprint",None)
  if o.get("schema_version")!=1:r.append("schema_version")
  if len(fp)!=64:r.append("inspection_fingerprint_missing")
  elif _s(_c(m))!=fp:r.append("inspection_fingerprint_mismatch")
  ready=not tuple(o.get("missing_files") or []) and not tuple(o.get("missing_test_ids") or []) and str(o.get("observed_baseline_commit") or "")==str(o.get("expected_baseline_commit") or "")
  if o.get("scope_ready_for_separate_preflight_review") is not ready:r.append("scope_readiness_false_claim")
  if o.get("inspection_only") is not True:r.append("inspection_only_required")
  if o.get("commands_executed") is not False:r.append("commands_executed_must_be_false")
  if o.get("files_modified") is not False:r.append("files_modified_must_be_false")
  for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
   if o.get(k) is not False:r.append(k+"_must_be_false")
  return Verification(not r,tuple(dict.fromkeys(r)))
