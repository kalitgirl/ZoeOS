import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.verified_proposal_ranking_adapter import VerifiedProposalRankingAdapter,VerifiedProposalRankingAdapterError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def features(risk=.30,trend="declining",mean=.65,clusters=2):
    f={"schema_version":1,"component_version":"1.21.5.5.19.55.4","record_kind":"zoeos_verified_reducer_bridge_output","source_reducer_input_fingerprint":"a"*64,"source_chain_tip_record_hash":"b"*64,"journal_fingerprints":["c"*64],"entry_count":3,"outcomes":{"successes":2,"failures":1,"success_rate":.666667,"failure_rate":.333333},"confidence":{"first":.78,"last":.71,"mean":mean,"trend":trend,"delta":-.07 if trend=="declining" else 0.0},"repeated_lessons":[],"failure_clusters":[{"failed_check":"validation failed","count":clusters}] if clusters else [],"recurring_next_steps":[],"component_reliability":{"Zoe Cognitive Core":{"success":2,"failure":1,"reliability":.666667}},"proposal_risk_signal":risk,"proposal_features_ready":True,"source_entries_independently_reverified":True,"reduction_only":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"code_modified":False}
    f["verified_reducer_output_fingerprint"]=hashlib.sha256(c(f)).hexdigest(); return f
CANDS=[
 {"candidate_id":"small","title":"Small reversible feature","summary":"bounded","benefit":.8,"confidence":.9,"reversibility":1.0,"testability":1.0,"risk":.1,"required_tests":["smoke","integrity"],"rollback_plan":"remove additive files","touches_invariants":[]},
 {"candidate_id":"broad","title":"Broad autonomous refactor","summary":"large scope","benefit":.95,"confidence":.55,"reversibility":.4,"testability":.5,"risk":.75,"required_tests":["integration"],"rollback_plan":"revert branch","touches_invariants":[]},
]
g=VerifiedProposalRankingAdapter()
r=g.rank(features(),CANDS,component_version="1.21.5.5.19.55.5")
assert g.verify(r).ok
assert r["selected_candidate"]["candidate_id"]=="small"
assert r["ranked_candidates"][0]["adaptive_risk"]>r["ranked_candidates"][0]["base_risk"]
assert r["execution_authorized"] is False
assert g.rank(features(),CANDS,component_version="1.21.5.5.19.55.5")["proposal_ranking_fingerprint"]==r["proposal_ranking_fingerprint"]
low=g.rank(features(risk=0,trend="stable",mean=.95,clusters=0),CANDS,component_version="1.21.5.5.19.55.5")
assert low["ranked_candidates"][0]["adaptive_risk"]<r["ranked_candidates"][0]["adaptive_risk"]
bad=features(); bad["proposal_risk_signal"]=.9
try: g.rank(bad,CANDS,component_version="1.21.5.5.19.55.5"); raise AssertionError
except VerifiedProposalRankingAdapterError as exc: assert "verified_reducer_output_fingerprint_mismatch" in str(exc)
badc=[dict(CANDS[0])]; badc[0]["touches_invariants"]=["single_zoe_avatar"]
try: g.rank(features(),badc,component_version="1.21.5.5.19.55.5"); raise AssertionError
except VerifiedProposalRankingAdapterError as exc: assert "protected_invariant_change_forbidden" in str(exc)
badc=[dict(CANDS[0])]; badc[0]["required_tests"]=[]
try: g.rank(features(),badc,component_version="1.21.5.5.19.55.5"); raise AssertionError
except VerifiedProposalRankingAdapterError as exc: assert "required_tests_missing" in str(exc)
badc=[dict(CANDS[0])]; badc[0]["rollback_plan"]=""
try: g.rank(features(),badc,component_version="1.21.5.5.19.55.5"); raise AssertionError
except VerifiedProposalRankingAdapterError as exc: assert "rollback_plan_missing" in str(exc)
changed=dict(r); changed["execution_authorized"]=True
assert "proposal_ranking_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(r); false["repository_action_performed"]=True; false.pop("proposal_ranking_fingerprint"); false["proposal_ranking_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "repository_action_performed_must_be_false" in g.verify(false).reasons
print(json.dumps({"verified_learned_features_consumed":"pass","small_reversible_candidate_selected":"pass","learned_risk_increases_adaptive_risk":"pass","lower_risk_history_is_less_conservative":"pass","deterministic_ranking":"pass","reducer_output_tamper_rejected":"pass","protected_single_zoe_invariant_enforced":"pass","required_tests_enforced":"pass","rollback_plan_enforced":"pass","ranking_tamper_detected":"pass","false_repository_action_claim_rejected":"pass"},indent=2))
