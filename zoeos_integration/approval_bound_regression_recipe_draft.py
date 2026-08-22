from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,re
from .review_bound_recurring_lesson_approval import ReviewBoundRecurringLessonApproval
class ApprovalBoundRegressionRecipeDraftError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class ApprovalBoundRegressionRecipeDraft:
    SAFE_TEST_ID=re.compile(r"^[A-Za-z0-9_.:/-]{1,160}$")
    @staticmethod
    def _safe_rel(x):
        p=Path(str(x))
        if p.is_absolute() or ".." in p.parts: raise ApprovalBoundRegressionRecipeDraftError("recipe_scope_path_escape")
        s=p.as_posix()
        if not s or s==".": raise ApprovalBoundRegressionRecipeDraftError("recipe_scope_path_invalid")
        return s
    @staticmethod
    def _verify_catalog(c):
        c=dict(c or {}); rs=[]; fp=str(c.get("catalog_fingerprint") or ""); m=dict(c); m.pop("catalog_fingerprint",None)
        if c.get("schema_version")!=1: rs.append("catalog_schema_version")
        if len(fp)!=64: rs.append("catalog_fingerprint_missing")
        elif _sha(_c(m))!=fp: rs.append("catalog_fingerprint_mismatch")
        if not isinstance(c.get("scopes"),dict) or not c.get("scopes"): rs.append("catalog_scopes_required")
        if c.get("commands_allowed") is not False: rs.append("catalog_commands_allowed_must_be_false")
        if c.get("arbitrary_paths_allowed") is not False: rs.append("catalog_arbitrary_paths_allowed_must_be_false")
        return tuple(dict.fromkeys(rs))
    def build(self,approval,scope_catalog,*,component_version):
        a=dict(approval or {}); c=dict(scope_catalog or {}); rs=list(ReviewBoundRecurringLessonApproval.verify(a).reasons)+list(self._verify_catalog(c))
        if a.get("decision")!="approved": rs.append("approval_decision_must_be_approved")
        if a.get("approved_for_regression_recipe_preparation") is not True: rs.append("recipe_preparation_approval_required")
        focus=tuple(dict.fromkeys(str(x).strip() for x in (a.get("focus_test_ids") or []) if str(x).strip()))
        if not focus: rs.append("focus_test_ids_required")
        scopes=dict(c.get("scopes") or {}); selected=[]
        for tid in focus:
            if not self.SAFE_TEST_ID.fullmatch(tid): rs.append("unsafe_focus_test_id:"+tid); continue
            if tid not in scopes: rs.append("unmapped_focus_test_id:"+tid); continue
            selected.append((tid,dict(scopes[tid] or {})))
        if not str(component_version or '').strip(): rs.append("component_version_required")
        rs=tuple(dict.fromkeys(rs))
        if rs: raise ApprovalBoundRegressionRecipeDraftError('|'.join(rs))
        files=set(); tests=set(); scope_ids=[]
        for tid,scope in selected:
            sid=str(scope.get('scope_id') or '').strip()
            if not sid: raise ApprovalBoundRegressionRecipeDraftError('scope_id_required:'+tid)
            scope_ids.append(sid); fs=tuple(self._safe_rel(x) for x in (scope.get('touched_files') or [])); ts=tuple(str(x).strip() for x in (scope.get('required_test_ids') or []) if str(x).strip())
            if not fs: raise ApprovalBoundRegressionRecipeDraftError('scope_touched_files_required:'+tid)
            if not ts: raise ApprovalBoundRegressionRecipeDraftError('scope_required_tests_required:'+tid)
            if tid not in ts: raise ApprovalBoundRegressionRecipeDraftError('focus_test_must_remain_required:'+tid)
            for x in ts:
                if not self.SAFE_TEST_ID.fullmatch(x): raise ApprovalBoundRegressionRecipeDraftError('unsafe_required_test_id:'+x)
            files.update(fs); tests.update(ts)
        r={'schema_version':1,'component_version':str(component_version),'source':'review_bound_recurring_lesson_approval','approval_fingerprint':a['approval_fingerprint'],'planner_fingerprint':a['planner_fingerprint'],'summary_fingerprint':a['summary_fingerprint'],'proposal_id':a['proposal_id'],'proposal_fingerprint':a['proposal_fingerprint'],'lesson_key':a['lesson_key'],'distinct_event_count':int(a['distinct_event_count']),'focus_test_ids':list(focus),'trusted_scope_catalog_fingerprint':c['catalog_fingerprint'],'trusted_scope_ids':sorted(scope_ids),'touched_files':sorted(files),'required_test_ids':sorted(tests),'draft_kind':'reviewable_regression_recipe','draft_only':True,'required_review':True,'advisory_only':True,'executable':False,'commands':[],'arbitrary_paths_allowed':False,'execution_authority':False,'staging_authority':False,'push_authority':False,'merge_authority':False,'promotion_authority':False,'claims_modified_code':False,'claims_executed':False,'claims_staged':False,'claims_pushed':False,'claims_merged':False,'claims_promoted':False}
        r['draft_recipe_fingerprint']=_sha(_c(r)); return r
    @staticmethod
    def verify(r):
        r=dict(r or {}); rs=[]; fp=str(r.get('draft_recipe_fingerprint') or ''); m=dict(r); m.pop('draft_recipe_fingerprint',None)
        if r.get('schema_version')!=1: rs.append('schema_version')
        if len(fp)!=64: rs.append('draft_recipe_fingerprint_missing')
        elif _sha(_c(m))!=fp: rs.append('draft_recipe_fingerprint_mismatch')
        for k in ('approval_fingerprint','planner_fingerprint','summary_fingerprint','proposal_fingerprint','trusted_scope_catalog_fingerprint'):
            if len(str(r.get(k) or ''))!=64: rs.append(k+'_required')
        if r.get('draft_only') is not True: rs.append('draft_only_required')
        if r.get('required_review') is not True: rs.append('required_review_must_be_true')
        if r.get('advisory_only') is not True: rs.append('advisory_only_must_be_true')
        if r.get('executable') is not False: rs.append('executable_must_be_false')
        if list(r.get('commands') or []): rs.append('commands_must_be_empty')
        if r.get('arbitrary_paths_allowed') is not False: rs.append('arbitrary_paths_allowed_must_be_false')
        if not tuple(r.get('touched_files') or []): rs.append('touched_files_required')
        if not tuple(r.get('required_test_ids') or []): rs.append('required_test_ids_required')
        for k in ('execution_authority','staging_authority','push_authority','merge_authority','promotion_authority','claims_modified_code','claims_executed','claims_staged','claims_pushed','claims_merged','claims_promoted'):
            if r.get(k) is not False: rs.append(k+'_must_be_false')
        return Verification(not rs,tuple(dict.fromkeys(rs)))
