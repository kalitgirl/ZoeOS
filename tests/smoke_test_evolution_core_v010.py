import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_evolution.safe_evolution_proposal_engine import SafeEvolutionProposalEngine,EvolutionProposalError

engine=SafeEvolutionProposalEngine()
obs=[{"change_id":"a","outcome":"success"},{"change_id":"b","outcome":"failure"},{"change_id":"c","outcome":"success"}]
cands=[
 {"candidate_id":"memory-calibration","title":"Calibrate learning confidence","summary":"Adjust confidence from verified outcomes.","benefit":0.8,"confidence":0.9,"reversibility":1.0,"testability":1.0,"risk":0.1,"required_tests":["confidence decreases after failure","confidence recovers after success"],"rollback_plan":"Revert to fixed confidence.","touches_invariants":[]},
 {"candidate_id":"novelty-budget","title":"Add novelty budget","summary":"Limit simultaneous experiments.","benefit":0.6,"confidence":0.8,"reversibility":1.0,"testability":0.9,"risk":0.1,"required_tests":["budget blocks excess experiments"],"rollback_plan":"Disable novelty budget.","touches_invariants":[]},
]
p=engine.propose(obs,cands,component_version="0.1.0")
assert engine.verify(p).ok
assert p["selected_candidate"]["candidate_id"]=="memory-calibration"
assert p["learning_summary"]["successful_changes_seen"]==2
assert p["learning_summary"]["failed_changes_seen"]==1
p2=engine.propose(obs,cands,component_version="0.1.0")
assert p2["evolution_proposal_fingerprint"]==p["evolution_proposal_fingerprint"]

for field,needle in [("rollback_plan","rollback_plan_missing"),("required_tests","required_tests_missing")]:
    bad=[dict(cands[0])]
    bad[0][field]="" if field=="rollback_plan" else []
    try:
        engine.propose(obs,bad,component_version="0.1.0"); raise AssertionError
    except EvolutionProposalError as e:
        assert needle in str(e)

bad=[dict(cands[0])]; bad[0]["touches_invariants"]=["canonical_zoe_identity"]
try:
    engine.propose(obs,bad,component_version="0.1.0"); raise AssertionError
except EvolutionProposalError as e:
    assert "protected_invariant_change_forbidden" in str(e)

changed=dict(p); changed["selected_candidate"]=dict(changed["selected_candidate"]); changed["selected_candidate"]["title"]="tampered"
assert "evolution_proposal_fingerprint_mismatch" in engine.verify(changed).reasons

false=dict(p); false["code_modified"]=True; false.pop("evolution_proposal_fingerprint")
c=lambda v:json.dumps(v,sort_keys=True,separators=(",",":")).encode()
false["evolution_proposal_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "code_modified_must_be_false" in engine.verify(false).reasons

print(json.dumps({
 "proposal_generation":"pass","learning_summary":"pass","deterministic_selection":"pass",
 "rollback_required":"pass","tests_required":"pass","protected_identity_invariant_enforced":"pass",
 "proposal_tamper_detected":"pass","false_code_modification_claim_rejected":"pass"
},indent=2))
