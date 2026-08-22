import copy,hashlib,json
from zoeos_integration.bound_plan_reuse_orchestrator import BoundPlanReuseOrchestrator,BoundPlanReuseOrchestratorError
def h(v): return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def proposal():
    p={'schema_version':1,'component_version':'1.21.5.5.19.55.12.13','record_kind':'zoeos_prepared_safe_next_step','candidate_id':'small','title':'Bounded','intent':'One tested change','files':['x.py'],'tests':['python3 t.py'],'rollback':'Remove files','risk_score':3,'selection_reasons':['tests'],'rejected_candidate_count':0,'learning_summary_fingerprint':'9'*64,'learning_rules_applied':['bounded'],'next_step_guidance':'small','proposal_only':True,'execution_authorized':False,'repository_mutation_authorized':False,'network_authorized':False,'project_command_authorized':False,'promotion_authorized':False}; p['safe_step_proposal_fingerprint']=h(p); return p
def snap(head='a'*40,clean=True,sha='1'*64):
    s={'schema_version':1,'component_version':'1.21.5.5.19.55.12.19','record_kind':'zoeos_project_state_snapshot','repository_full_name':'kalitgirl/ZoeOS','branch':'agent/example','head_sha':head,'working_tree_clean':clean,'file_count':1,'files':[{'path':'x.py','bytes':100,'sha256':sha}],'inspection_only':True,'execution_authorized':False,'repository_mutation_authorized':False,'network_authorized':False,'project_command_authorized':False,'push_authorized':False,'merge_authorized':False,'release_authorized':False,'promotion_authorized':False}; s['snapshot_fingerprint']=h(s); return s
o=BoundPlanReuseOrchestrator(); n=0; p=proposal(); b=snap(); c=snap()
d=o.decide(p,b,c,component_version='1.21.5.5.19.55.12.21'); assert d['can_reuse_bound_plan'] and d['required_next_action']=='reuse_bound_plan'; n+=1
assert o.verify(d); n+=1
d2=o.decide(p,b,snap(head='b'*40,sha='2'*64),component_version='x'); assert not d2['can_reuse_bound_plan'] and 'head_sha_changed' in d2['blockers'] and 'project_files_changed' in d2['blockers']; n+=1
d3=o.decide(p,b,snap(clean=False),component_version='x'); assert 'current_working_tree_not_clean' in d3['blockers']; n+=1
tp=copy.deepcopy(p); tp['title']='changed'
try: o.decide(tp,b,c,component_version='x'); raise AssertionError()
except BoundPlanReuseOrchestratorError: n+=1
ts=copy.deepcopy(c); ts['head_sha']='c'*40
try: o.decide(p,b,ts,component_version='x'); raise AssertionError()
except BoundPlanReuseOrchestratorError: n+=1
td=dict(d); td['can_reuse_bound_plan']=False; assert not o.verify(td); n+=1
assert all(d[k] is False for k in ('execution_authorized','repository_mutation_authorized','network_authorized','project_command_authorized','push_authorized','merge_authorized','release_authorized','promotion_authorized')); n+=1
print(f'PASS: {n} checks')
