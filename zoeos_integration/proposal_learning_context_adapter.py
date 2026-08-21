from __future__ import annotations
import hashlib,json
class ProposalLearningContextAdapterError(ValueError): pass
def _c(v): return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(_c(v)).hexdigest()
class ProposalLearningContextAdapter:
    @staticmethod
    def verify_readiness_summary(s):
        v=dict(s or {}); fp=str(v.get('readiness_learning_summary_fingerprint') or ''); u=dict(v); u.pop('readiness_learning_summary_fingerprint',None)
        if v.get('record_kind')!='zoeos_readiness_learning_summary' or len(fp)!=64 or _h(u)!=fp: return False
        if v.get('summary_only') is not True or v.get('source_record_count')!=len(v.get('source_learning_fingerprints',[])): return False
        if not v.get('reusable_lessons'): return False
        for k in ('execution_authorized','repository_mutation_authorized','network_authorized','project_command_authorized','push_authorized','merge_authorized','release_authorized','promotion_authorized'):
            if v.get(k) is not False: return False
        return True
    def adapt(self,s,*,component_version):
        if not self.verify_readiness_summary(s): raise ProposalLearningContextAdapterError('readiness_summary_not_verified')
        if not str(component_version or '').strip(): raise ProposalLearningContextAdapterError('component_version_required')
        lessons=sorted({str(x).strip() for x in s.get('reusable_lessons',[]) if str(x).strip()})
        blockers=list(s.get('ranked_blockers',[]) or [])
        bits=[]
        if blockers:
            top=blockers[0]; bits.append(f"Address highest-frequency readiness blocker first: {top.get('reason')} ({top.get('count')} observed).")
        bits.append(str(s.get('proposal_guidance') or '').strip())
        out={'schema_version':1,'component_version':str(component_version),'record_kind':'zoeos_verified_evolution_learning_summary',
             'entry_count':int(s.get('source_record_count') or 0),'success_count':int(s.get('success_count') or 0),
             'failure_count':int(s.get('failure_count') or 0),'reusable_rules':lessons,
             'source_entry_fingerprints':list(s.get('source_learning_fingerprints') or []),
             'next_step_guidance':' '.join(x for x in bits if x).strip(),
             'source_readiness_learning_summary_fingerprint':s['readiness_learning_summary_fingerprint'],
             'learning_only':True,'execution_authorized':False,'code_modified':False,'repository_action_performed':False,
             'network_action_performed':False,'project_command_executed':False}
        out['learning_summary_fingerprint']=_h(out); return out
    @staticmethod
    def verify(ctx):
        v=dict(ctx or {}); fp=str(v.get('learning_summary_fingerprint') or ''); u=dict(v); u.pop('learning_summary_fingerprint',None)
        return v.get('record_kind')=='zoeos_verified_evolution_learning_summary' and len(fp)==64 and _h(u)==fp and v.get('entry_count')==len(v.get('source_entry_fingerprints',[])) and bool(v.get('reusable_rules')) and v.get('learning_only') is True and all(v.get(k) is False for k in ('execution_authorized','code_modified','repository_action_performed','network_action_performed','project_command_executed'))
