import hashlib,json,copy
from zoeos_integration.readiness_learning_summary import ReadinessLearningSummaryBuilder,ReadinessLearningSummaryError
def c(v): return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def h(v): return hashlib.sha256(c(v)).hexdigest()
def rec(outcome,blockers,lessons,seed):
    ready=outcome=='ready'
    r={'schema_version':1,'component_version':'1.21.5.5.19.55.12.15','record_kind':'zoeos_readiness_learning_record','source_readiness_fingerprint':seed*64,'candidate_id':'candidate','repository_full_name':'kalitgirl/ZoeOS','branch':'agent/example','head_sha':'1'*40,'outcome':outcome,'blocker_reasons':blockers,'success_delta':1 if ready else 0,'failure_delta':0 if ready else 1,'reusable_lessons':lessons,'learning_only':True,'execution_authorized':False,'repository_mutation_authorized':False,'network_authorized':False,'project_command_authorized':False,'push_authorized':False,'merge_authorized':False,'release_authorized':False,'promotion_authorized':False}
    r['readiness_learning_fingerprint']=h(r); return r
b=ReadinessLearningSummaryBuilder(); n=0
r1=rec('ready',[],['preserve exact test evidence'],'a')
r2=rec('blocked',['exact_test_set_required'],['collect exact proposal tests'],'b')
r3=rec('blocked',['exact_test_set_required','protected_branch_forbidden'],['use isolated branch'],'c')
s=b.build([r1,r2,r3],component_version='1.21.5.5.19.55.12.16')
assert s['source_record_count']==3; n+=1
assert (s['success_count'],s['failure_count'])==(1,2); n+=1
assert s['success_rate']==0.333333; n+=1
assert s['ranked_blockers'][0]=={'reason':'exact_test_set_required','count':2}; n+=1
assert b.verify(s); n+=1
try: b.build([r1,r1],component_version='x'); raise AssertionError()
except ReadinessLearningSummaryError: n+=1
t=copy.deepcopy(r2); t['failure_delta']=0
try: b.build([t],component_version='x'); raise AssertionError()
except ReadinessLearningSummaryError: n+=1
x=dict(s); x['success_count']=9; assert not b.verify(x); n+=1
try: b.build([],component_version='x'); raise AssertionError()
except ReadinessLearningSummaryError: n+=1
print(f'PASS: {n} checks')
