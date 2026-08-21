import copy,hashlib,json
from zoeos_integration.proposal_learning_context_adapter import ProposalLearningContextAdapter,ProposalLearningContextAdapterError
def c(v): return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def h(v): return hashlib.sha256(c(v)).hexdigest()
s={'schema_version':1,'component_version':'1.21.5.5.19.55.12.16','record_kind':'zoeos_readiness_learning_summary','source_record_count':3,'source_learning_fingerprints':['a'*64,'b'*64,'c'*64],'repository_full_names':['kalitgirl/ZoeOS'],'success_count':1,'failure_count':2,'success_rate':0.333333,'reusable_lessons':['collect exact proposal tests','preserve exact test evidence','use isolated branch'],'ranked_blockers':[{'reason':'exact_test_set_required','count':2},{'reason':'protected_branch_forbidden','count':1}],'proposal_guidance':'preserve successful readiness invariants and address blockers before selecting the next bounded safe step','summary_only':True,'execution_authorized':False,'repository_mutation_authorized':False,'network_authorized':False,'project_command_authorized':False,'push_authorized':False,'merge_authorized':False,'release_authorized':False,'promotion_authorized':False}
s['readiness_learning_summary_fingerprint']=h(s)
a=ProposalLearningContextAdapter(); n=0
x=a.adapt(s,component_version='1.21.5.5.19.55.12.17')
assert x['record_kind']=='zoeos_verified_evolution_learning_summary'; n+=1
assert (x['entry_count'],x['success_count'],x['failure_count'])==(3,1,2); n+=1
assert x['reusable_rules']==sorted(s['reusable_lessons']); n+=1
assert x['next_step_guidance'].startswith('Address highest-frequency readiness blocker first: exact_test_set_required (2 observed).'); n+=1
assert x['source_readiness_learning_summary_fingerprint']==s['readiness_learning_summary_fingerprint']; n+=1
assert a.verify(x); n+=1
assert all(x[k] is False for k in ('execution_authorized','code_modified','repository_action_performed','network_action_performed','project_command_executed')); n+=1
b=copy.deepcopy(s); b['failure_count']=99
try: a.adapt(b,component_version='x'); raise AssertionError()
except ProposalLearningContextAdapterError: n+=1
t=dict(x); t['reusable_rules']=['changed']; assert not a.verify(t); n+=1
try: a.adapt(s,component_version=''); raise AssertionError()
except ProposalLearningContextAdapterError: n+=1
print(f'PASS: {n} checks')
