from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json
class BoundedChangePlanError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class BoundedChangePlan:
    @staticmethod
    def _safe_rel(x):
        p=Path(str(x))
        if p.is_absolute() or ".." in p.parts: raise BoundedChangePlanError("change_plan_path_escape")
        s=p.as_posix()
        if not s or s==".": raise BoundedChangePlanError("change_plan_path_invalid")
        return s
    @staticmethod
    def _verify_binding(b):
        b=dict(b or {}); rs=[]; fp=str(b.get("scope_review_fingerprint") or ""); m=dict(b); m.pop("scope_review_fingerprint",None)
        if b.get("schema_version")!=1: rs.append("schema_version")
        if len(fp)!=64: rs.append("scope_review_fingerprint_missing")
        elif _sha(_c(m))!=fp: rs.append("scope_review_fingerprint_mismatch")
        if b.get("decision")!="approved": rs.append("scope_review_decision_must_be_approved")
        if b.get("approved_for_change_plan_preparation") is not True: rs.append("change_plan_preparation_approval_required")
        if b.get("scope_is_frozen") is not True: rs.append("scope_must_be_frozen")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if b.get(k) is not False: rs.append(k+"_must_be_false")
        return tuple(dict.fromkeys(rs))
    def build(self,binding,*,file_intents,component_version):
        b=dict(binding or {}); rs=list(self._verify_binding(b))
        files=tuple(self._safe_rel(x) for x in (b.get("approved_candidate_files") or [])); tests=tuple(str(x).strip() for x in (b.get("approved_required_test_ids") or []) if str(x).strip())
        if not files: rs.append("approved_candidate_files_required")
        if not tests: rs.append("approved_required_test_ids_required")
        if not str(component_version or '').strip(): rs.append("component_version_required")
        intents={}
        for raw in file_intents or []:
            row=dict(raw or {}); path=self._safe_rel(row.get("path")); intent=str(row.get("intent") or '').strip()
            if path in intents: rs.append('duplicate_file_intent:'+path); continue
            if path not in files: rs.append('file_outside_frozen_scope:'+path); continue
            if not intent: rs.append('file_intent_required:'+path)
            if any(tok in intent for tok in ('```','$(', '`')): rs.append('unsafe_file_intent:'+path)
            intents[path]=intent
        for path in files:
            if path not in intents: rs.append('missing_file_intent:'+path)
        rs=tuple(dict.fromkeys(rs))
        if rs: raise BoundedChangePlanError('|'.join(rs))
        plan={"schema_version":1,"component_version":str(component_version),"source":"review_bound_file_scope_approval","scope_review_fingerprint":b["scope_review_fingerprint"],"frozen_candidate_files":list(files),"required_test_ids":list(tests),"file_intents":[{"path":p,"intent":intents[p]} for p in files],"plan_only":True,"scope_is_frozen":True,"required_review":True,"advisory_only":True,"executable":False,"commands":[],"patches":[],"write_actions":[],"claims_files_modified":False,"claims_tests_executed":False,"review_required_before_any_code_change":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
        plan["change_plan_fingerprint"]=_sha(_c(plan)); return plan
    @staticmethod
    def verify(p):
        p=dict(p or {}); rs=[]; fp=str(p.get("change_plan_fingerprint") or ''); m=dict(p); m.pop("change_plan_fingerprint",None)
        if p.get("schema_version")!=1: rs.append("schema_version")
        if len(fp)!=64: rs.append("change_plan_fingerprint_missing")
        elif _sha(_c(m))!=fp: rs.append("change_plan_fingerprint_mismatch")
        files=list(p.get("frozen_candidate_files") or []); intents=list(p.get("file_intents") or [])
        if [str(x.get("path") or '') for x in intents]!=files: rs.append("file_intents_must_exactly_match_frozen_scope")
        for k,want in (("plan_only",True),("scope_is_frozen",True),("required_review",True),("advisory_only",True),("executable",False),("claims_files_modified",False),("claims_tests_executed",False),("review_required_before_any_code_change",True)):
            if p.get(k) is not want: rs.append(k+"_invalid")
        for k in ("commands","patches","write_actions"):
            if p.get(k): rs.append(k+"_must_be_empty")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if p.get(k) is not False: rs.append(k+"_must_be_false")
        return Verification(not rs,tuple(dict.fromkeys(rs)))
