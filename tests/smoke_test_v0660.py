import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.promotion_outcome_learning_ledger import PromotionOutcomeLearningLedger
from zoeos_integration.promotion_outcome_planner_bridge import PromotionOutcomePlannerBridge
class Base:
    def __init__(self,r,a=None):self.r=dict(r);self.a=list(a or [])
    def propose(self):return {'state':{'control_files_ok':True},'recommended':dict(self.r),'alternatives':[dict(x) for x in self.a]}
def p(pid,score,source):return {'proposal_id':pid,'title':pid,'reason':'test','risk':'low','success_condition':'passes','required_inputs':[],'blocked_by':[],'score':score,'executable':False,'source':source}
tmp=Path(tempfile.mkdtemp()); path=tmp/'learning.jsonl'; l=PromotionOutcomeLearningLedger(path); A='a'*64; B='b'*64
def e(outcome,failed,recipe,packet,outfp):return {'event_type':'learned_promotion_outcome','outcome':outcome,'failed_checks':failed,'packet_fingerprint':packet*64,'learned_recipe_fingerprint':recipe,'outcome_fingerprint':outfp*64,'advisory_only':True}
for args in [('failed',['promotion_release_not_observed'],A,'1','2'),('failed',['promotion_release_not_observed'],A,'3','4'),('failed',['promotion_ref_mismatch'],B,'5','6'),('failed',['promotion_ref_mismatch'],B,'7','8')]:l.append_event(e(*args))
r=PromotionOutcomePlannerBridge(Base(p('static',80,'static')),l).propose(); assert r['recommended']['source']=='verified_promotion_outcome_learning' and r['recommended']['learning_scope']=='learned_recipe' and r['recommended']['executable'] is False
for source in ('control_plane','release_validation_history','verified_execution_learning','verified_preflight_learning','verified_recipe_promotion_learning','verified_promotion_history'):
    r=PromotionOutcomePlannerBridge(Base(p('existing',70,source)),l).propose(); assert r['recommended']['proposal_id']=='existing' and any(x.get('source')=='verified_promotion_outcome_learning' for x in r['alternatives'])
r=PromotionOutcomePlannerBridge(Base(p('static',80,'static')),l).propose(); learned=[r['recommended'],*r['alternatives']]; assert {x['learned_recipe_fingerprint'] for x in learned if x.get('learning_scope')=='learned_recipe'}=={A,B}; assert not any(x.get('learning_scope')=='global' and x.get('failure_key') in {'promotion_release_not_observed','promotion_ref_mismatch'} for x in learned)
fresh=PromotionOutcomeLearningLedger(tmp/'fresh.jsonl');fresh.append_event(e('failed',['one_off'],A,'9','a')); assert PromotionOutcomePlannerBridge(Base(p('static',80,'static')),fresh).propose()['recommended']['proposal_id']=='static'
lines=path.read_text().splitlines(); first=json.loads(lines[0]);first['outcome']='succeeded';lines[0]=json.dumps(first,sort_keys=True);path.write_text('\n'.join(lines)+'\n'); r=PromotionOutcomePlannerBridge(Base(p('static',80,'static')),PromotionOutcomeLearningLedger(path)).propose(); assert r['recommended']['proposal_id']=='static' and r['state']['promotion_outcome_learning_status']=='corrupt'
try:PromotionOutcomePlannerBridge(Base(p('static',80,'static')),object());raise AssertionError
except TypeError:pass
print(json.dumps({'recipe_specific_learning_can_replace_static':'pass','non_static_priority_preserved':'pass','duplicate_generic_suppressed':'pass','recipes_separate':'pass','one_off_no_change':'pass','corrupt_learning_ignored':'pass','arbitrary_source_rejected':'pass','learned_non_executable':'pass'},indent=2))
