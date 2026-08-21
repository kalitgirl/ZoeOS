from __future__ import annotations
import hashlib,json
from .snapshot_drift_guard import SnapshotDriftGuard,SnapshotDriftGuardError
class BoundPlanReuseOrchestratorError(ValueError): pass
def _c(v): return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(_c(v)).hexdigest()
class BoundPlanReuseOrchestrator:
    @staticmethod
    def verify_proposal(p):
        v=dict(p or {}); fp=str(v.get('safe_step_proposal_fingerprint') or ''); u=dict(v); u.pop('safe_step_proposal_fingerprint',None)
        if v.get('schema_version')!=1 or v.get('record_kind')!='zoeos_prepared_safe_next_step': return False
        if len(fp)!=64 or _h(u)!=fp or v.get('proposal_only') is not True: return False
        if not v.get('candidate_id') or not v.get('files') or not v.get('tests') or not v.get('rollback'): return False
        return all(v.get(k) is False for k in ('execution_authorized','repository_mutation_authorized','network_authorized','project_command_authorized','promotion_authorized'))
    def decide(self,p,baseline,current,*,component_version):
        if not self.verify_proposal(p): raise BoundPlanReuseOrchestratorError('proposal_not_verified')
        version=str(component_version or '').strip()
        if not version: raise BoundPlanReuseOrchestratorError('component_version_required')
        try: drift=SnapshotDriftGuard().compare(baseline,current,component_version=version)
        except SnapshotDriftGuardError as e: raise BoundPlanReuseOrchestratorError('snapshot_drift_check_failed:'+str(e)) from e
        can_reuse=(drift['drift_detected'] is False and current.get('working_tree_clean') is True)
        out={'schema_version':1,'component_version':version,'record_kind':'zoeos_bound_plan_reuse_decision','candidate_id':p['candidate_id'],'safe_step_proposal_fingerprint':p['safe_step_proposal_fingerprint'],'baseline_snapshot_fingerprint':baseline['snapshot_fingerprint'],'current_snapshot_fingerprint':current['snapshot_fingerprint'],'drift_decision_fingerprint':drift['drift_decision_fingerprint'],'can_reuse_bound_plan':can_reuse,'required_next_action':'reuse_bound_plan' if can_reuse else 'invalidate_and_prepare_new_safe_step','blockers':[] if can_reuse else list(drift['blockers']),'orchestration_only':True,'execution_authorized':False,'repository_mutation_authorized':False,'network_authorized':False,'project_command_authorized':False,'push_authorized':False,'merge_authorized':False,'release_authorized':False,'promotion_authorized':False}
        out['bound_plan_reuse_fingerprint']=_h(out); return out
    @staticmethod
    def verify(d):
        v=dict(d or {}); fp=str(v.get('bound_plan_reuse_fingerprint') or ''); u=dict(v); u.pop('bound_plan_reuse_fingerprint',None)
        if v.get('schema_version')!=1 or v.get('record_kind')!='zoeos_bound_plan_reuse_decision': return False
        if len(fp)!=64 or _h(u)!=fp or v.get('orchestration_only') is not True: return False
        reuse=v.get('can_reuse_bound_plan') is True
        if v.get('required_next_action')!=('reuse_bound_plan' if reuse else 'invalidate_and_prepare_new_safe_step'): return False
        if reuse and v.get('blockers'): return False
        for k in ('safe_step_proposal_fingerprint','baseline_snapshot_fingerprint','current_snapshot_fingerprint','drift_decision_fingerprint'):
            if len(str(v.get(k) or ''))!=64: return False
        return all(v.get(k) is False for k in ('execution_authorized','repository_mutation_authorized','network_authorized','project_command_authorized','push_authorized','merge_authorized','release_authorized','promotion_authorized'))
