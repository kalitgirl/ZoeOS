from __future__ import annotations
import hashlib,json

class ReadinessLearningSummaryError(ValueError): pass

def _canon(v): return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(_canon(v)).hexdigest()

class ReadinessLearningSummaryBuilder:
    @staticmethod
    def verify_record(r):
        v=dict(r or {}); fp=str(v.get('readiness_learning_fingerprint') or ''); u=dict(v); u.pop('readiness_learning_fingerprint',None)
        if v.get('record_kind')!='zoeos_readiness_learning_record': return False
        if len(fp)!=64 or _sha(u)!=fp: return False
        if v.get('learning_only') is not True or not v.get('reusable_lessons'): return False
        if (v.get('success_delta'),v.get('failure_delta')) not in ((1,0),(0,1)): return False
        if v.get('outcome')=='ready' and v.get('blocker_reasons'): return False
        if v.get('outcome')=='blocked' and not v.get('blocker_reasons'): return False
        for k in ('execution_authorized','repository_mutation_authorized','network_authorized','project_command_authorized','push_authorized','merge_authorized','release_authorized','promotion_authorized'):
            if v.get(k) is not False: return False
        return True

    def build(self,records,*,component_version):
        items=[dict(x or {}) for x in (records or [])]
        if not component_version: raise ReadinessLearningSummaryError('component_version_required')
        if not items: raise ReadinessLearningSummaryError('records_required')
        fps=[]; lessons=set(); blockers={}; success=failure=0; repos=set()
        for r in items:
            if not self.verify_record(r): raise ReadinessLearningSummaryError('record_not_verified')
            fp=r['readiness_learning_fingerprint']
            if fp in fps: raise ReadinessLearningSummaryError('duplicate_learning_fingerprint')
            fps.append(fp); success+=r['success_delta']; failure+=r['failure_delta']
            if r.get('repository_full_name'): repos.add(r['repository_full_name'])
            lessons.update(str(x).strip() for x in r.get('reusable_lessons',[]) if str(x).strip())
            for x in r.get('blocker_reasons',[]):
                x=str(x).strip()
                if x: blockers[x]=blockers.get(x,0)+1
        out={
            'schema_version':1,'component_version':str(component_version),'record_kind':'zoeos_readiness_learning_summary',
            'source_record_count':len(items),'source_learning_fingerprints':sorted(fps),'repository_full_names':sorted(repos),
            'success_count':success,'failure_count':failure,'success_rate':round(success/max(1,success+failure),6),
            'reusable_lessons':sorted(lessons),
            'ranked_blockers':[{'reason':k,'count':blockers[k]} for k in sorted(blockers,key=lambda x:(-blockers[x],x))],
            'proposal_guidance':'preserve successful readiness invariants and address the highest-frequency blockers before selecting the next bounded safe step',
            'summary_only':True,'execution_authorized':False,'repository_mutation_authorized':False,'network_authorized':False,
            'project_command_authorized':False,'push_authorized':False,'merge_authorized':False,'release_authorized':False,'promotion_authorized':False
        }
        out['readiness_learning_summary_fingerprint']=_sha(out); return out

    @staticmethod
    def verify(s):
        v=dict(s or {}); fp=str(v.get('readiness_learning_summary_fingerprint') or ''); u=dict(v); u.pop('readiness_learning_summary_fingerprint',None)
        return v.get('record_kind')=='zoeos_readiness_learning_summary' and len(fp)==64 and _sha(u)==fp and v.get('summary_only') is True and v.get('source_record_count')==len(v.get('source_learning_fingerprints',[]))
