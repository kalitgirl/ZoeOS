from __future__ import annotations
import hashlib,json

class SnapshotDriftGuardError(ValueError): pass

def _c(v): return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(_c(v)).hexdigest()

class SnapshotDriftGuard:
    @staticmethod
    def verify_snapshot(s):
        v=dict(s or {}); fp=str(v.get('snapshot_fingerprint') or ''); u=dict(v); u.pop('snapshot_fingerprint',None)
        if v.get('schema_version')!=1 or v.get('record_kind')!='zoeos_project_state_snapshot': return False
        if len(fp)!=64 or _h(u)!=fp or v.get('inspection_only') is not True: return False
        if v.get('file_count')!=len(v.get('files') or []): return False
        for k in ('execution_authorized','repository_mutation_authorized','network_authorized','project_command_authorized','push_authorized','merge_authorized','release_authorized','promotion_authorized'):
            if v.get(k) is not False: return False
        return True

    def compare(self,baseline,current,*,component_version):
        if not self.verify_snapshot(baseline): raise SnapshotDriftGuardError('baseline_snapshot_not_verified')
        if not self.verify_snapshot(current): raise SnapshotDriftGuardError('current_snapshot_not_verified')
        version=str(component_version or '').strip()
        if not version: raise SnapshotDriftGuardError('component_version_required')
        if baseline['repository_full_name']!=current['repository_full_name']: raise SnapshotDriftGuardError('repository_identity_changed')
        b={x['path']:x for x in baseline['files']}; c={x['path']:x for x in current['files']}
        added=sorted(set(c)-set(b)); removed=sorted(set(b)-set(c))
        modified=sorted(p for p in set(b)&set(c) if b[p]['sha256']!=c[p]['sha256'] or b[p]['bytes']!=c[p]['bytes'])
        branch_changed=baseline['branch']!=current['branch']; head_changed=baseline['head_sha']!=current['head_sha']
        clean_state_changed=baseline['working_tree_clean']!=current['working_tree_clean']
        drift=bool(added or removed or modified or branch_changed or head_changed or clean_state_changed)
        blockers=[]
        if branch_changed: blockers.append('branch_changed')
        if head_changed: blockers.append('head_sha_changed')
        if current['working_tree_clean'] is not True: blockers.append('current_working_tree_not_clean')
        if added or removed or modified: blockers.append('project_files_changed')
        out={'schema_version':1,'component_version':version,'record_kind':'zoeos_snapshot_drift_decision',
             'repository_full_name':current['repository_full_name'],'baseline_snapshot_fingerprint':baseline['snapshot_fingerprint'],
             'current_snapshot_fingerprint':current['snapshot_fingerprint'],'baseline_branch':baseline['branch'],'current_branch':current['branch'],
             'baseline_head_sha':baseline['head_sha'],'current_head_sha':current['head_sha'],'drift_detected':drift,
             'safe_to_reuse_bound_plan':not drift,'added_files':added,'removed_files':removed,'modified_files':modified,
             'branch_changed':branch_changed,'head_changed':head_changed,'clean_state_changed':clean_state_changed,
             'blockers':blockers,'required_next_action':'reinspect_and_rebuild_bound_plan' if drift else 'bound_plan_may_be_reused',
             'guard_only':True,'execution_authorized':False,'repository_mutation_authorized':False,'network_authorized':False,
             'project_command_authorized':False,'push_authorized':False,'merge_authorized':False,'release_authorized':False,'promotion_authorized':False}
        out['drift_decision_fingerprint']=_h(out); return out

    @staticmethod
    def verify(d):
        v=dict(d or {}); fp=str(v.get('drift_decision_fingerprint') or ''); u=dict(v); u.pop('drift_decision_fingerprint',None)
        if v.get('schema_version')!=1 or v.get('record_kind')!='zoeos_snapshot_drift_decision': return False
        if len(fp)!=64 or _h(u)!=fp or v.get('guard_only') is not True: return False
        drift=v.get('drift_detected') is True
        changed=bool(v.get('added_files') or v.get('removed_files') or v.get('modified_files') or v.get('branch_changed') or v.get('head_changed') or v.get('clean_state_changed'))
        if drift!=changed or v.get('safe_to_reuse_bound_plan') is not (not drift): return False
        expected='reinspect_and_rebuild_bound_plan' if drift else 'bound_plan_may_be_reused'
        if v.get('required_next_action')!=expected: return False
        return all(v.get(k) is False for k in ('execution_authorized','repository_mutation_authorized','network_authorized','project_command_authorized','push_authorized','merge_authorized','release_authorized','promotion_authorized'))
