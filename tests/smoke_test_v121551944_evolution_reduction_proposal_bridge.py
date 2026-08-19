
import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.evolution_reduction_proposal_bridge import EvolutionReductionProposalBridge,EvolutionReductionProposalBridgeError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def reduction(risk=0.30,trend="declining",mean=0.60,clusters=2):
    r={"schema_version":1,"component_version":"1.21.5.5.19.43","record_kind":"zoeos_evolution_journal_reduction","journal_entry_count":4,"journal_fingerprints":["a"*64,"b"*64],"outcomes":{"successes":2,"failures":1,"rollbacks":1},"confidence":{"first":0.7,"last":0.58,"mean":mean,"trend":trend,"delta":-0.12 if trend=="declining" else 0.0},"repeated_lessons":[{"lesson":"keep hashes exact","count":2}],"failure_clusters":[{"failed_check":"hash mismatch","count":clusters}] if clusters else [],"recurring_next_steps":[],"component_reliability":{"Zoe Cognitive Core":{"success":2,"failure":1,"rollback":1,"reliability":0.375}},"proposal_risk_signal":risk,"reducer_output_is_advisory_only":True,"requires_independent_proposal_validation":True,"repository_action_performed":False,"code_modified":False,"project_command_executed":False,"branch_created":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
    r["evolution_reduction_fingerprint"]=hashlib.sha256(c(r)).hexdigest()
    return r

candidates=[
    {"candidate_id":"small-reversible-step","title":"Small reversible step","summary":"bounded change","benefit":0.8,"confidence":0.9,"reversibility":1.0,"testability":1.0,"risk":0.1,"required_tests":["smoke","integrity"],"rollback_plan":"revert the additive files","touches_invariants":[]},
    {"candidate_id":"large-autonomous-step","title":"Large autonomous step","summary":"broad mutation","benefit":0.95,"confidence":0.55,"reversibility":0.4,"testability":0.6,"risk":0.75,"required_tests":["integration"],"rollback_plan":"disable broad executor","touches_invariants":[]},
]

g=EvolutionReductionProposalBridge()
p=g.build(reduction(),candidates,component_version="1.21.5.5.19.44")
assert g.verify(p).ok
assert p["selected_candidate"]["candidate_id"]=="small-reversible-step"
assert p["selected_candidate"]["adaptive_risk"]>p["selected_candidate"]["base_risk"]
assert p["proposal_only"] is True

p2=g.build(reduction(),candidates,component_version="1.21.5.5.19.44")
assert p2["evolution_reduction_proposal_fingerprint"]==p["evolution_reduction_proposal_fingerprint"]

low=g.build(reduction(risk=0.0,trend="stable",mean=0.9,clusters=0),candidates,component_version="1.21.5.5.19.44")
assert low["selected_candidate"]["adaptive_risk"]<p["selected_candidate"]["adaptive_risk"]

bad=reduction(); bad["proposal_risk_signal"]=0.9
try:
    g.build(bad,candidates,component_version="1.21.5.5.19.44")
    raise AssertionError
except EvolutionReductionProposalBridgeError as exc:
    assert "reduction_fingerprint_mismatch" in str(exc)

badc=[dict(candidates[0])]; badc[0]["touches_invariants"]=["single_zoe_avatar"]
try:
    g.build(reduction(),badc,component_version="1.21.5.5.19.44")
    raise AssertionError
except EvolutionReductionProposalBridgeError as exc:
    assert "protected_invariant_change_forbidden" in str(exc)

badc=[dict(candidates[0])]; badc[0]["rollback_plan"]=""
try:
    g.build(reduction(),badc,component_version="1.21.5.5.19.44")
    raise AssertionError
except EvolutionReductionProposalBridgeError as exc:
    assert "rollback_plan_missing" in str(exc)

changed=dict(p); changed["learned_features"]=dict(changed["learned_features"]); changed["learned_features"]["proposal_risk_signal"]=0
assert "proposal_fingerprint_mismatch" in g.verify(changed).reasons

false=dict(p); false["project_command_executed"]=True
false.pop("evolution_reduction_proposal_fingerprint")
false["evolution_reduction_proposal_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "project_command_executed_must_be_false" in g.verify(false).reasons

print(json.dumps({"verified_reduction_consumed":"pass","bounded_candidate_selected":"pass","adaptive_risk_from_reduction":"pass","lower_risk_history_is_less_conservative":"pass","deterministic_proposal":"pass","reduction_tamper_rejected":"pass","protected_single_zoe_invariant_enforced":"pass","rollback_plan_required":"pass","proposal_tamper_detected":"pass","false_project_command_claim_rejected":"pass"},indent=2))
