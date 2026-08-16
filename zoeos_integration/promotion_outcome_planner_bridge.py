from __future__ import annotations
from dataclasses import dataclass,asdict
import re
from .promotion_outcome_learning_ledger import PromotionOutcomeLearningLedger,PromotionOutcomeLearningError
@dataclass(frozen=True)
class PromotionOutcomePlannerLearningState:
    learning_status:str; record_count:int; recipe_signal_count:int; global_signal_count:int; learning_error:str|None=None
    def to_dict(self): return asdict(self)
class PromotionOutcomePlannerBridge:
    def __init__(self,base_planner,learning_ledger,min_count=2):
        if not isinstance(learning_ledger,PromotionOutcomeLearningLedger): raise TypeError('promotion_outcome_learning_ledger_required')
        self.base_planner=base_planner; self.learning_ledger=learning_ledger; self.min_count=max(2,int(min_count))
    @staticmethod
    def _safe(v): return re.sub(r'[^a-z0-9]+','_',str(v).lower()).strip('_')[:72] or 'unknown'
    @classmethod
    def _recipe(cls,s):
        recipe=str(s['learned_recipe_fingerprint']); key=str(s['key']); count=int(s['count'])
        return {'proposal_id':f'harden_outcome_recipe_{recipe[:12]}_{cls._safe(key)}','title':f'Harden learned-recipe promotion blocker: {key}','reason':f'{key} blocked {count} verified factual promotion outcome(s) for learned recipe {recipe[:12]}.','risk':'low','success_condition':'A deterministic regression or trusted-promoter check prevents or explicitly recovers from this blocker for the same learned recipe.','required_inputs':[],'blocked_by':[],'score':min(99,95+count),'executable':False,'advisory_only':True,'source':'verified_promotion_outcome_learning','learning_scope':'learned_recipe','learned_recipe_fingerprint':recipe,'failure_key':key}
    @classmethod
    def _global(cls,s):
        key=str(s['key']); count=int(s['count'])
        return {'proposal_id':f'harden_outcome_global_{cls._safe(key)}','title':f'Harden recurring factual promotion blocker: {key}','reason':f'{key} blocked {count} verified factual promotion outcome(s).','risk':'low','success_condition':'A deterministic regression or trusted-promoter check prevents or explicitly recovers from the recurring blocker.','required_inputs':[],'blocked_by':[],'score':min(94,88+count),'executable':False,'advisory_only':True,'source':'verified_promotion_outcome_learning','learning_scope':'global','failure_key':key}
    def _learning(self):
        v=self.learning_ledger.verify_integrity()
        if not v.ok:return PromotionOutcomePlannerLearningState('corrupt',v.record_count,0,0,f'{v.reason}:line={v.bad_line}'),[]
        try:signals=self.learning_ledger.learning_signals(self.min_count)
        except PromotionOutcomeLearningError as exc:return PromotionOutcomePlannerLearningState('corrupt',v.record_count,0,0,str(exc)),[]
        rs=[s for s in signals if s.get('kind')=='recurring_learned_recipe_promotion_blocker']; gs=[s for s in signals if s.get('kind')=='recurring_promotion_blocker']
        learned=[self._recipe(s) for s in rs]; keys={str(s.get('key')) for s in rs}; learned.extend(self._global(s) for s in gs if str(s.get('key')) not in keys)
        return PromotionOutcomePlannerLearningState('verified',v.record_count,len(rs),len(gs),None),learned
    @staticmethod
    def _sort(items):
        rank={'learned_recipe':2,'global':1}
        return sorted((dict(x) for x in items),key=lambda x:(-int(x.get('score') or 0),-rank.get(str(x.get('learning_scope') or ''),0),str(x.get('proposal_id') or '')))
    def propose(self):
        base=dict(self.base_planner.propose() or {}); state=dict(base.get('state') or {}); rec=dict(base.get('recommended') or {}); alts=[dict(x) for x in (base.get('alternatives') or [])]; ls,learned=self._learning()
        state.update({'promotion_outcome_learning_status':ls.learning_status,'promotion_outcome_learning_record_count':ls.record_count,'promotion_outcome_learning_recipe_signal_count':ls.recipe_signal_count,'promotion_outcome_learning_global_signal_count':ls.global_signal_count,'promotion_outcome_learning_error':ls.learning_error})
        if str(rec.get('source') or 'static')!='static': alts.extend(learned); return {'state':state,'recommended':rec,'alternatives':self._sort(alts)}
        if not learned:return {'state':state,'recommended':rec,'alternatives':self._sort(alts)}
        candidates=self._sort([rec,*alts,*learned]); return {'state':state,'recommended':candidates[0],'alternatives':candidates[1:]}
