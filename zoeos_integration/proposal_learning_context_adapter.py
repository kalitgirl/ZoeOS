from __future__ import annotations
import hashlib,json
class ProposalLearningContextAdapterError(ValueError): pass
def _c(v): return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(_c(v)).hexdigest()
class ProposalLearningContextAdapter:
    @staticmethod
    def verify_readiness_summary(s):
        v=dict(s or {}); fp=str(v.get('readiness_learning_summary_fingerprint') or ''); u=dict(v); u.pop('readiness_learning_summary_fingerprint',None)
        if v.get('schema_version')!=1 or v.get('record_kind')!='zoeos_readiness_learning_summary': return False
        if len(fp)!=64 or _h(u)!=fp or v.get('summary_only') is not True: return False
        fps=list(v.get('source_learning_fingerprints') or []); n=int(v.get('source_record_count') or 0)
        success=int(v.get('success_count') or 0); failure=int(v.get('failure_count') or 0)
        if n<=0 or n!=len(fps) or success<0 or failure<0 or success+failure!=n: return False
        if len(set(fps))!=len(fps) or any(len(str(x))!=64 for x in fps): return False
        if not v.get('reusable_lessons'): return False
        prev=None
        for b in list(v.get('ranked_blockers') or []):
            if not isinstance(b,dict): return False
            reason=str(b.get('reason') or '').strip()
            try: count=int(b.get('count'))
            except (TypeError,ValueError): return False
            if not reason or count<=0 or (prev is not None and count>prev): return False
            prev=count
        for k in ('execution_authorized','repository_mutation_authorized','network_authorized','project_command_authorized','push_authorized','merge_authorized','release_authorized','promotion_authorized'):
            if v.get(k) is not False: return False
        return True
    def adapt(self,s,*,component_version):
        if not self.verify_readiness_summary(s): raise ProposalLearningContextAdapterError('readiness_summary_not_verified')
        version=str(component_version or '').strip()
        if not version: raise ProposalLearningContextAdapterError('component_version_required')
        lessons=sorted({str(x).strip() for x in s.get('reusable_lessons',[]) if str(x).strip()})
        blockers=list(s.get('ranked_blockers') or []); bits=[]
        if blockers:
            top=blockers[0]; bits.append(f"Address highest-frequency readiness blocker first: {top['reason']} ({int(top['count'])} observed).")
        guidance=str(s.get('proposal_guidance') or '').strip()
        if guidance: bits.append(guidance)
        out={'schema_version':1,'component_version':version,'record_kind':'zoeos_verified_evolution_learning_summary',
             'entry_count':int(s['source_record_count']),'success_count':int(s['success_count']),'failure_count':int(s['failure_count']),
             'reusable_rules':lessons,'source_entry_fingerprints':list(s['source_learning_fingerprints']),
             'next_step_guidance':' '.join(bits).strip(),'source_readiness_learning_summary_fingerprint':s['readiness_learning_summary_fingerprint'],
             'learning_only':True,'execution_authorized':False,'code_modified':False,'repository_action_performed':False,'network_action_performed':False,'project_command_executed':False}
        out['learning_summary_fingerprint']=_h(out); return out
    @staticmethod
    def verify(ctx):
        v=dict(ctx or {}); fp=str(v.get('learning_summary_fingerprint') or ''); u=dict(v); u.pop('learning_summary_fingerprint',None)
        if v.get('schema_version')!=1 or v.get('record_kind')!='zoeos_verified_evolution_learning_summary': return False
        if len(fp)!=64 or _h(u)!=fp: return False
        n=int(v.get('entry_count') or 0); s=int(v.get('success_count') or 0); f=int(v.get('failure_count') or 0); fps=list(v.get('source_entry_fingerprints') or [])
        if n<=0 or s+f!=n or n!=len(fps) or len(set(fps))!=n or not v.get('reusable_rules') or v.get('learning_only') is not True: return False
        return all(v.get(k) is False for k in ('execution_authorized','code_modified','repository_action_performed','network_action_performed','project_command_executed'))
