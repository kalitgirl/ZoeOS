import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.verified_proposal_validation_gate import VerifiedProposalValidationGate,VerifiedProposalValidationGateError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def ranking(risk=.40,confidence=.80,reversibility=.95,testability=.95,touches=None):
    cand={"candidate_id":"small","title":"Small reversible feature","summary":"bounded","benefit":.8,"confidence":confidence,"reversibility":reversibility,"testability":testability,"base_risk":.1,"adaptive_risk":risk,"required_tests":["smoke","integrity"],"rollback_plan":"remove additive files","touches_invariants":touches or [],"score":.7}
    r={"schema_version":1,"component_version":"1.21.5.5.19.55.5","record_kind":"zoeos_verified_proposal_ranking","source_verified_reducer_output_fingerprint":"a"*64,"source_entry_count":3,"learned_risk_signal":.3,"confidence_trend":"declining","ranked_candidates":[cand],"selected_candidate":cand,"selection_rule":"bounded","protected_invariants":["canonical_zoe_identity","single_zoe_avatar","owner_authorization_boundary","stable_validation_gate","no_destructive_unreviewed_changes"],"tests_and_rollback_required":True,"ranking_only":True,"execution_authorized":False,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"code_modified":False}
    r["proposal_ranking_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
g=VerifiedProposalValidationGate(); d=g.validate(ranking(),component_version="1.21.5.5.19.55.6")
assert g.verify(d).ok and d["execution_preparation_permitted_next"] is True and d["validation_only"] is True
assert g.validate(ranking(),component_version="1.21.5.5.19.55.6")["proposal_validation_fingerprint"]==d["proposal_validation_fingerprint"]
for kwargs,needle in [({"risk":.61},"adaptive_risk_above_threshold"),({"confidence":.54},"confidence_below_threshold"),({"reversibility":.69},"reversibility_below_threshold"),({"testability":.74},"testability_below_threshold"),({"touches":["single_zoe_avatar"]},"protected_invariant_change_forbidden")]:
    try: g.validate(ranking(**kwargs),component_version="1.21.5.5.19.55.6"); raise AssertionError
    except VerifiedProposalValidationGateError as exc: assert needle in str(exc)
bad=ranking(); bad["selected_candidate"]["rollback_plan"]=""; bad.pop("proposal_ranking_fingerprint"); bad["proposal_ranking_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: g.validate(bad,component_version="1.21.5.5.19.55.6"); raise AssertionError
except VerifiedProposalValidationGateError as exc: assert "rollback_plan_missing" in str(exc)
bad=ranking(); bad["selected_candidate"]["required_tests"]=[]; bad.pop("proposal_ranking_fingerprint"); bad["proposal_ranking_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: g.validate(bad,component_version="1.21.5.5.19.55.6"); raise AssertionError
except VerifiedProposalValidationGateError as exc: assert "required_tests_missing" in str(exc)
tam=ranking(); tam["selected_candidate"]["adaptive_risk"]=.01
try: g.validate(tam,component_version="1.21.5.5.19.55.6"); raise AssertionError
except VerifiedProposalValidationGateError as exc: assert "proposal_ranking_fingerprint_mismatch" in str(exc)
changed=dict(d); changed["adaptive_risk"]=0; assert "proposal_validation_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(d); false["repository_action_performed"]=True; false.pop("proposal_validation_fingerprint"); false["proposal_validation_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "repository_action_performed_must_be_false" in g.verify(false).reasons
print(json.dumps({"valid_ranked_proposal_permitted":"pass","deterministic_validation_decision":"pass","adaptive_risk_threshold_enforced":"pass","confidence_threshold_enforced":"pass","reversibility_threshold_enforced":"pass","testability_threshold_enforced":"pass","protected_single_zoe_invariant_enforced":"pass","rollback_plan_required":"pass","required_tests_enforced":"pass","ranking_tamper_rejected":"pass","decision_tamper_detected":"pass","false_repository_action_claim_rejected":"pass"},indent=2))
