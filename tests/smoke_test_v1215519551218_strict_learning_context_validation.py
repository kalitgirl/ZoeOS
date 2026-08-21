import copy,hashlib,json
from zoeos_integration.proposal_learning_context_adapter import ProposalLearningContextAdapter,ProposalLearningContextAdapterError
def c(v): return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def h(v): return hashlib.sha256(c(v)).hexdigest()
def make():
    s={'schema_version':1,'component_version':'1.21.5.5.19.55.12.16','record_kind':'zoeos_readiness_learning_summary','source_record_count':3,'source_learning_fingerprints':['a'*64,'b'*64,'c'*64],'repository_full_names':['kalitgirl/ZoeOS'],'success_count':1,'failure_count':2,'success_rate':0.333333,'reusable_lessons':['collect exact proposal tests','preserve exact test evidence','use isolated branch'],'ranked_blockers':[{'reason':'exact_test_set_required','count':2},{'reason':'protected_branch_forbidden','count':1}],'proposal_guidance':'preserve successful readiness invariants and address blockers','summary_only':True,'execution_authorized':False,'repository_mutation_authorized':False,'network_authorized':False,'project_command_authorized':False,'push_authorized':False,'merge_authorized':False,'release_authorized':False,'promotion_authorized':False}
    s['readiness_learning_summary_fingerprint']=h(s); return s
a=ProposalLearningContextAdapter(); n=0; s=make()
ctx=a.adapt(s,component_version='1.21.5.5.19.55.12.18'); assert a.verify(ctx); n+=1
assert (ctx['entry_count'],ctx['success_count'],ctx['failure_count'])==(3,1,2); n+=1
for mutate in ('schema','counts','dupe','ranking'):
    b=make()
    if mutate=='schema': b['schema_version']=2
    elif mutate=='counts': b['failure_count']=1
    elif mutate=='dupe': b['source_learning_fingerprints']=['a'*64,'a'*64,'c'*64]
    else: b['ranked_blockers']=[{'reason':'low','count':1},{'reason':'high','count':2}]
    b['readiness_learning_summary_fingerprint']=h({k:v for k,v in b.items() if k!='readiness_learning_summary_fingerprint'})
    try: a.adapt(b,component_version='x'); raise AssertionError(mutate+' accepted')
    except ProposalLearningContextAdapterError: n+=1
t=dict(ctx); t['failure_count']=99; assert not a.verify(t); n+=1
t=dict(ctx); t['source_entry_fingerprints']=['a'*64]*3; t['learning_summary_fingerprint']=h({k:v for k,v in t.items() if k!='learning_summary_fingerprint'}); assert not a.verify(t); n+=1
assert all(ctx[k] is False for k in ('execution_authorized','code_modified','repository_action_performed','network_action_performed','project_command_executed')); n+=1
print(f'PASS: {n} checks')
