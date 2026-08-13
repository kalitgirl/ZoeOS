from __future__ import annotations
from collections import Counter
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json
SCHEMA_VERSION=1
GENESIS_HASH='GENESIS'
class PromotionOutcomeLearningError(RuntimeError): pass
@dataclass(frozen=True)
class PromotionOutcomeLearningVerification:
    ok:bool; record_count:int; bad_line:int|None=None; reason:str|None=None
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class PromotionOutcomeLearningLedger:
    def __init__(self,path): self.path=Path(path)
    def _lines(self): return [] if not self.path.exists() else self.path.read_text(encoding='utf-8').splitlines()
    def verify_integrity(self):
        prev=GENESIS_HASH; count=0
        for n,line in enumerate(self._lines(),1):
            if not line.strip(): return PromotionOutcomeLearningVerification(False,count,n,'blank_line')
            try:r=json.loads(line)
            except Exception:return PromotionOutcomeLearningVerification(False,count,n,'invalid_json')
            if r.get('schema_version')!=1:return PromotionOutcomeLearningVerification(False,count,n,'schema_version')
            if r.get('sequence')!=count+1:return PromotionOutcomeLearningVerification(False,count,n,'sequence')
            if r.get('previous_hash')!=prev:return PromotionOutcomeLearningVerification(False,count,n,'previous_hash')
            exp=str(r.get('record_hash') or '')
            if len(exp)!=64:return PromotionOutcomeLearningVerification(False,count,n,'record_hash_missing')
            m=dict(r);m.pop('record_hash',None)
            if _sha(_c(m))!=exp:return PromotionOutcomeLearningVerification(False,count,n,'record_hash_mismatch')
            prev=exp;count+=1
        return PromotionOutcomeLearningVerification(True,count)
    def _require(self):
        v=self.verify_integrity()
        if not v.ok: raise PromotionOutcomeLearningError(f'promotion_outcome_learning_corrupt:line={v.bad_line}:reason={v.reason}')
        return v
    @staticmethod
    def _validated_event(e):
        e=dict(e or {})
        if e.get('event_type')!='learned_promotion_outcome': raise ValueError('unsupported_event_type')
        if e.get('outcome') not in {'succeeded','failed'}: raise ValueError('invalid_outcome')
        if e.get('advisory_only') is not True: raise ValueError('advisory_only_required')
        packet=str(e.get('packet_fingerprint') or ''); recipe=str(e.get('learned_recipe_fingerprint') or ''); outcome_fp=str(e.get('outcome_fingerprint') or '')
        for k,v in [('packet_fingerprint',packet),('learned_recipe_fingerprint',recipe),('outcome_fingerprint',outcome_fp)]:
            if len(v)!=64: raise ValueError(k+'_required')
        failed=sorted(dict.fromkeys(str(x) for x in (e.get('failed_checks') or [])))
        if e['outcome']=='succeeded' and failed: raise ValueError('successful_outcome_cannot_have_failed_checks')
        return e['outcome'],failed,packet,recipe,outcome_fp
    def append_event(self,e):
        outcome,failed,packet,recipe,outcome_fp=self._validated_event(e); v=self._require(); lines=self._lines(); prev=GENESIS_HASH if not lines else json.loads(lines[-1])['record_hash']
        r={'schema_version':1,'sequence':v.record_count+1,'outcome':outcome,'failed_checks':failed,'packet_fingerprint':packet,'learned_recipe_fingerprint':recipe,'outcome_fingerprint':outcome_fp,'previous_hash':prev}
        r['record_hash']=_sha(_c(r)); self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.path.open('a',encoding='utf-8') as f:f.write(json.dumps(r,sort_keys=True)+'\n')
        return r
    def read(self): self._require(); return [json.loads(x) for x in self._lines() if x.strip()]
    def summarize(self):
        records=self.read(); outcomes=Counter(r['outcome'] for r in records); global_b=Counter(); recipe_b=Counter()
        for r in records:
            if r['outcome']!='failed': continue
            for check in r.get('failed_checks') or []: global_b[check]+=1; recipe_b[(r['learned_recipe_fingerprint'],check)]+=1
        return {'record_count':len(records),'outcome_counts':dict(sorted(outcomes.items())),'failed_check_counts':dict(sorted(global_b.items())),'recipe_failed_check_counts':[{'learned_recipe_fingerprint':recipe,'failed_check':check,'count':count} for (recipe,check),count in sorted(recipe_b.items(),key=lambda i:(-i[1],i[0][0],i[0][1]))]}
    def learning_signals(self,min_count=2):
        threshold=max(2,int(min_count)); s=self.summarize(); out=[]
        for item in s['recipe_failed_check_counts']:
            if item['count']>=threshold: out.append({'kind':'recurring_learned_recipe_promotion_blocker','learned_recipe_fingerprint':item['learned_recipe_fingerprint'],'key':item['failed_check'],'count':item['count'],'advisory_only':True})
        for key,count in sorted(s['failed_check_counts'].items(),key=lambda i:(-i[1],i[0])):
            if count>=threshold: out.append({'kind':'recurring_promotion_blocker','key':key,'count':count,'advisory_only':True})
        return out
