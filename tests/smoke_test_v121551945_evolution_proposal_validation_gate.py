import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.evolution_proposal_validation_gate import EvolutionProposalValidationGate,EvolutionProposalValidationGateError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def prop(risk=.4,conf=.8,rev=.95,test=.95,touches=None):
 p={"schema_version":1,"component_version":"1.21.5.5.19.44","record_kind":"zoeos_evolution_reduction_proposal_bridge","evolution_reduction_fingerprint":"a"*64,"journal_entry_count":5,"learned_features":{},"selected_candidate":{"candidate_id":"small-reversible-step","title":"Small","summary":"bounded","benefit":.8,"confidence":conf,"reversibility":rev,"testability":test,"base_risk":.1,"adaptive_risk":risk,"required_tests":["smoke","integrity"],"rollback_plan":"revert additive files","touches_invariants":touches or [],"score":.7},"selection_rule":"bounded","raw_journal_not_required_by_bridge":True,"reduction_must_be_verified":True,"protected_invariants":["canonical_zoe_identity","single_zoe_avatar","owner_authorization_boundary","stable_validation_gate","no_destructive_unreviewed_changes"],"requires_tests_and_rollback":True,"requires_independent_validation_before_execution":True,"proposal_only":True,"repository_action_performed":False,"code_modified":False,"project_command_executed":False,"branch_created":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
 p["evolution_reduction_proposal_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p
g=EvolutionProposalValidationGate(); d=g.validate(prop(),component_version="1.21.5.5.19.45"); assert g.verify(d).ok
assert g.validate(prop(),component_version="1.21.5.5.19.45")["proposal_validation_fingerprint"]==d["proposal_validation_fingerprint"]
for kwargs,needle in [({"risk":.61},"adaptive_risk_above_threshold"),({"conf":.54},"confidence_below_threshold"),({"rev":.69},"reversibility_below_threshold"),({"test":.74},"testability_below_threshold"),({"touches":["single_zoe_avatar"]},"protected_invariant_change_forbidden")]:
 try: g.validate(prop(**kwargs),component_version="1.21.5.5.19.45"); raise AssertionError
 except EvolutionProposalValidationGateError as e: assert needle in str(e)
bad=prop(); bad["selected_candidate"]["rollback_plan"]=""; bad.pop("evolution_reduction_proposal_fingerprint"); bad["evolution_reduction_proposal_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: g.validate(bad,component_version="1.21.5.5.19.45"); raise AssertionError
except EvolutionProposalValidationGateError as e: assert "rollback_plan_missing" in str(e)
bad=prop(); bad["selected_candidate"]["required_tests"]=[]; bad.pop("evolution_reduction_proposal_fingerprint"); bad["evolution_reduction_proposal_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: g.validate(bad,component_version="1.21.5.5.19.45"); raise AssertionError
except EvolutionProposalValidationGateError as e: assert "required_tests_missing" in str(e)
tam=prop(); tam["selected_candidate"]["adaptive_risk"]=.01
try: g.validate(tam,component_version="1.21.5.5.19.45"); raise AssertionError
except EvolutionProposalValidationGateError as e: assert "proposal_fingerprint_mismatch" in str(e)
changed=dict(d); changed["adaptive_risk"]=0; assert "proposal_validation_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(d); false["project_command_executed"]=True; false.pop("proposal_validation_fingerprint"); false["proposal_validation_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "project_command_executed_must_be_false" in g.verify(false).reasons
print(json.dumps({"valid_bounded_proposal_permitted":"pass","deterministic_validation_decision":"pass","adaptive_risk_threshold_enforced":"pass","confidence_threshold_enforced":"pass","reversibility_threshold_enforced":"pass","testability_threshold_enforced":"pass","protected_single_zoe_invariant_enforced":"pass","rollback_plan_required":"pass","required_tests_enforced":"pass","proposal_tamper_rejected":"pass","decision_tamper_detected":"pass","false_project_command_claim_rejected":"pass"},indent=2))
