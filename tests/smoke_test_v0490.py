import hashlib,json,sys,types
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
def canon(v): return json.dumps(v,sort_keys=True,separators=(',',':')).encode()
m=types.ModuleType('zoeos_integration.promotion_readiness')
from dataclasses import dataclass,asdict
@dataclass(frozen=True)
class D:
 ready_for_reviewed_promotion:bool; reasons:tuple; request_fingerprint:str|None; result_fingerprint:str|None; baseline_commit:str|None; target_branch:str|None; required_test_ids:tuple; merge_authority:bool=False; promotion_authority:bool=False
 def to_dict(self): return asdict(self)
class G:
 def validate(self,r,s,*,current_baseline_commit=None):
  reasons=[]
  if hashlib.sha256(canon({k:v for k,v in r.items() if k!='request_fingerprint'})).hexdigest()!=r.get('request_fingerprint'): reasons.append('request_fingerprint_mismatch')
  if hashlib.sha256(canon({k:v for k,v in s.items() if k!='result_fingerprint'})).hexdigest()!=s.get('result_fingerprint'): reasons.append('result_fingerprint_mismatch')
  if s.get('request_fingerprint')!=r.get('request_fingerprint'): reasons.append('request_result_fingerprint_mismatch')
  if s.get('baseline_commit')!=r.get('baseline_commit'): reasons.append('request_result_baseline_mismatch')
  if current_baseline_commit is not None and current_baseline_commit!=r.get('baseline_commit'): reasons.append('current_baseline_commit_mismatch')
  if s.get('target_branch')!=r.get('target_branch'): reasons.append('request_result_target_branch_mismatch')
  if tuple(s.get('required_test_ids') or ())!=tuple(r.get('required_test_ids') or ()): reasons.append('request_result_test_ids_mismatch')
  if s.get('validation_status')!='passed': reasons.append('validation_not_passed')
  return D(not reasons,tuple(reasons),r.get('request_fingerprint'),s.get('result_fingerprint'),r.get('baseline_commit'),r.get('target_branch'),tuple(r.get('required_test_ids') or ()),False,False)
m.PromotionReadinessGate=G;sys.modules['zoeos_integration.promotion_readiness']=m
from zoeos_integration.provenance_promotion_readiness import ProvenanceAwarePromotionReadinessGate
baseline='eeb5fd9a9d0413a5b5c773f3f4079d3e9776b0fe'
r={'schema_version':1,'baseline_commit':baseline,'target_branch':'feature/v049','required_test_ids':['compile','smoke'],'execution_authority':False,'push_authority':False,'merge_authority':False,'promotion_authority':False,'recipe_provenance_bound':True,'recipe_provenance_fingerprint':'a'*64,'recipe_catalog_fingerprint':'b'*64,'recipe_fingerprint':'c'*64,'provenance_stage_readiness_checked':True}
r['request_fingerprint']=hashlib.sha256(canon(r)).hexdigest()
s={'schema_version':1,'request_fingerprint':r['request_fingerprint'],'baseline_commit':baseline,'target_branch':r['target_branch'],'required_test_ids':['compile','smoke'],'validation_status':'passed','recipe_provenance_bound':True,'recipe_provenance_fingerprint':'a'*64,'recipe_catalog_fingerprint':'b'*64,'recipe_fingerprint':'c'*64,'provenance_stage_readiness_checked':True,'provenance_staging_request_fingerprint':r['request_fingerprint']}
s['result_fingerprint']=hashlib.sha256(canon(s)).hexdigest()
g=ProvenanceAwarePromotionReadinessGate();d=g.validate(r,s,current_baseline_commit=baseline);assert d.ready_for_reviewed_promotion and d.recipe_provenance_checked and not d.merge_authority
lr={k:v for k,v in r.items() if not k.startswith('recipe_') and k!='provenance_stage_readiness_checked'};lr.pop('request_fingerprint');lr['request_fingerprint']=hashlib.sha256(canon(lr)).hexdigest()
ls={k:v for k,v in s.items() if not k.startswith('recipe_') and not k.startswith('provenance_')};ls['request_fingerprint']=lr['request_fingerprint'];ls.pop('result_fingerprint');ls['result_fingerprint']=hashlib.sha256(canon(ls)).hexdigest();ld=g.validate(lr,ls,current_baseline_commit=baseline);assert ld.ready_for_reviewed_promotion and not ld.recipe_provenance_checked
assert 'request_result_provenance_bound_mismatch' in g.validate(r,ls,current_baseline_commit=baseline).reasons
for k,reason in [('recipe_provenance_fingerprint','request_result_recipe_provenance_fingerprint_mismatch'),('recipe_catalog_fingerprint','request_result_recipe_catalog_fingerprint_mismatch'),('recipe_fingerprint','request_result_recipe_fingerprint_mismatch')]:
 x=dict(s);x[k]='d'*64;x.pop('result_fingerprint');x['result_fingerprint']=hashlib.sha256(canon(x)).hexdigest();assert reason in g.validate(r,x,current_baseline_commit=baseline).reasons
x=dict(s);x['provenance_staging_request_fingerprint']='f'*64;x.pop('result_fingerprint');x['result_fingerprint']=hashlib.sha256(canon(x)).hexdigest();assert 'result_provenance_staging_request_fingerprint_mismatch' in g.validate(r,x,current_baseline_commit=baseline).reasons
x=dict(s);x['provenance_stage_readiness_checked']=False;x.pop('result_fingerprint');x['result_fingerprint']=hashlib.sha256(canon(x)).hexdigest();assert 'result_provenance_stage_readiness_not_checked' in g.validate(r,x,current_baseline_commit=baseline).reasons
x=dict(s);x['validation_status']='failed';x.pop('result_fingerprint');x['result_fingerprint']=hashlib.sha256(canon(x)).hexdigest();blocked=g.validate(r,x,current_baseline_commit=baseline);assert 'validation_not_passed' in blocked.reasons
e=g.learning_event(blocked);assert e['advisory_only'] and e['recipe_fingerprint']=='c'*64 and 'test_results' not in json.dumps(e)
print(json.dumps({'matching_bound_lineage_allows_promotion_readiness':'pass','legacy_pair_backward_compatible':'pass','bound_state_mismatch_rejected':'pass','provenance_fingerprint_mismatch_rejected':'pass','catalog_fingerprint_mismatch_rejected':'pass','recipe_fingerprint_mismatch_rejected':'pass','staging_request_lineage_mismatch_rejected':'pass','missing_stage_readiness_proof_rejected':'pass','base_promotion_gate_remains_authoritative':'pass','privacy_minimised_recipe_learning_event':'pass','no_merge_or_promotion_authority':'pass'},indent=2))
