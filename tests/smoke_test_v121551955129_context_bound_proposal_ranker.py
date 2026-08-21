import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.context_bound_proposal_ranker import ContextBoundProposalRanker,ContextBoundProposalRankerError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def ctx(posture='conservative',failure=.25,clean=True,protected=False,permit=True):
    x={'schema_version':1,'component_version':'12.8','record_kind':'zoeos_learning_informed_proposal_context','source_self_state_fingerprint':'1'*64,'source_learning_summary_fingerprint':'2'*64,'head_sha':'a'*40,'current_branch':'agent/evolution','clean_repository':clean,'protected_branch':protected,'blockers':[] if clean and not protected else ['dirty_repository' if not clean else 'protected_branch'],'historical_success_count':3,'historical_failure_count':1,'historical_failure_rate':failure,'reusable_rules':['prefer reversible changes','require tests'],'proposal_posture':posture,'new_proposal_permitted':permit,'next_safe_action':'x','read_only_context':True,'execution_authorized':False,'code_modified':False,'repository_action_performed':False,'network_action_performed':False,'project_command_executed':False,'commit_created':False,'push_performed':False}
    x['proposal_context_fingerprint']=hashlib.sha256(c(x)).hexdigest(); return x
C=[{'candidate_id':'small','title':'Small safe feature','benefit':.8,'confidence':.9,'reversibility':1,'testability':1,'risk':.1,'required_tests':['smoke'],'rollback_plan':'remove additive files','touches_invariants':[],'satisfies_rules':['prefer reversible changes','require tests']},{'candidate_id':'broad','title':'Broad refactor','benefit':.95,'confidence':.55,'reversibility':.4,'testability':.5,'risk':.7,'required_tests':['integration'],'rollback_plan':'revert branch','touches_invariants':[],'satisfies_rules':['require tests']}]
g=ContextBoundProposalRanker(); r=g.rank(ctx(),C,component_version='12.9')
assert g.verify(r).ok and r['selected_candidate']['candidate_id']=='small'
assert r['selected_candidate']['rule_alignment']==1.0
assert g.rank(ctx(),C,component_version='12.9')['context_bound_ranking_fingerprint']==r['context_bound_ranking_fingerprint']
normal=g.rank(ctx(posture='normal',failure=.05),C,component_version='12.9')
assert normal['ranked_candidates'][0]['adaptive_risk']<r['ranked_candidates'][0]['adaptive_risk']
for bad,needle in [(ctx(clean=False,permit=False),'new_proposal_not_permitted'),(ctx(protected=True,permit=False),'protected_branch_rejected')]:
    try: g.rank(bad,C,component_version='12.9'); raise AssertionError
    except ContextBoundProposalRankerError as e: assert needle in str(e)
bad=ctx(); bad['head_sha']='b'*40
try: g.rank(bad,C,component_version='12.9'); raise AssertionError
except ContextBoundProposalRankerError as e: assert 'proposal_context_fingerprint_mismatch' in str(e)
badc=[dict(C[0])]; badc[0]['touches_invariants']=['single_zoe_avatar']
try: g.rank(ctx(),badc,component_version='12.9'); raise AssertionError
except ContextBoundProposalRankerError as e: assert 'protected_invariant_change_forbidden' in str(e)
badc=[dict(C[0])]; badc[0]['required_tests']=[]
try: g.rank(ctx(),badc,component_version='12.9'); raise AssertionError
except ContextBoundProposalRankerError as e: assert 'required_tests_missing' in str(e)
changed=dict(r); changed['execution_authorized']=True
assert 'context_bound_ranking_fingerprint_mismatch' in g.verify(changed).reasons
print(json.dumps({'verified_context_consumed':'pass','small_rule_aligned_candidate_selected':'pass','historical_risk_changes_adaptive_risk':'pass','dirty_state_rejected':'pass','protected_branch_rejected':'pass','context_tamper_rejected':'pass','protected_single_zoe_invariant_enforced':'pass','required_tests_enforced':'pass','ranking_tamper_detected':'pass'},indent=2))