import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.evolution_journal_proposal_bridge import EvolutionJournalProposalBridge,EvolutionJournalProposalBridgeError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def journal(cid,outcome,after,failed=None,rollback=False):
 e={"schema_version":1,"component_version":"1.21.5.5.19.40","record_kind":"zoeos_evolution_outcome_journal_entry","change_id":cid,"component":"Zoe Cognitive Core","from_version":"x","to_version":"y","outcome":outcome,"evidence_quality":1.0,"confidence_before":0.7,"confidence_delta":0.08 if outcome=="success" else (-0.22 if outcome=="rollback" else -0.15),"confidence_after":after,"tests_run":["smoke"],"failed_checks":failed or [],"rollback_performed":rollback,"lesson":"learn","next_safe_step":"continue","learning_signal_ready":True,"safe_for_future_proposal_ranking":True,"journal_only":True,"repository_action_performed":False,"code_modified":False,"project_command_executed":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}; e["evolution_journal_fingerprint"]=hashlib.sha256(c(e)).hexdigest(); return e
candidates=[{"candidate_id":"persistent-evolution-journal","title":"Persist evolution journal","summary":"append-only local journal","benefit":0.9,"confidence":0.85,"reversibility":1.0,"testability":1.0,"risk":0.1,"required_tests":["append deterministic","tamper detected"],"rollback_plan":"disable persistence","touches_invariants":[]},{"candidate_id":"autonomous-executor","title":"Execute automatically","summary":"direct mutation","benefit":0.95,"confidence":0.5,"reversibility":0.3,"testability":0.6,"risk":0.85,"required_tests":["safety"],"rollback_plan":"disable executor","touches_invariants":[]}]
g=EvolutionJournalProposalBridge(); history=[journal("a","success",0.78),journal("b","failure",0.55,["test failed"])]
r=g.build(history,candidates,component_version="1.21.5.5.19.41"); assert g.verify(r).ok; assert r["selected_candidate"]["candidate_id"]=="persistent-evolution-journal"; assert r["selected_candidate"]["adaptive_risk"]>r["selected_candidate"]["base_risk"]
r2=g.build(history,candidates,component_version="1.21.5.5.19.41"); assert r2["evolution_bridge_fingerprint"]==r["evolution_bridge_fingerprint"]
rr=g.build([journal("a","success",0.78),journal("c","rollback",0.40,["regression"],True)],candidates,component_version="1.21.5.5.19.41"); assert rr["selected_candidate"]["adaptive_risk"]>r["selected_candidate"]["adaptive_risk"]
bad=[dict(history[0])]; bad[0]["lesson"]="tampered"
try: g.build(bad,candidates,component_version="1.21.5.5.19.41"); raise AssertionError
except EvolutionJournalProposalBridgeError as e: assert "journal_fingerprint_mismatch" in str(e)
try: g.build([history[0],history[0]],candidates,component_version="1.21.5.5.19.41"); raise AssertionError
except EvolutionJournalProposalBridgeError as e: assert "duplicate_journal_entry" in str(e)
bc=[dict(candidates[0])]; bc[0]["touches_invariants"]=["canonical_zoe_identity"]
try: g.build(history,bc,component_version="1.21.5.5.19.41"); raise AssertionError
except EvolutionJournalProposalBridgeError as e: assert "protected_invariant_change_forbidden" in str(e)
bc=[dict(candidates[0])]; bc[0]["required_tests"]=[]
try: g.build(history,bc,component_version="1.21.5.5.19.41"); raise AssertionError
except EvolutionJournalProposalBridgeError as e: assert "required_tests_missing" in str(e)
changed=dict(r); changed["selected_candidate"]=dict(changed["selected_candidate"]); changed["selected_candidate"]["adaptive_risk"]=0
assert "evolution_bridge_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(r); false["project_command_executed"]=True; false.pop("evolution_bridge_fingerprint"); false["evolution_bridge_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "project_command_executed_must_be_false" in g.verify(false).reasons
print(json.dumps({"verified_journal_entries_consumed":"pass","adaptive_risk_uses_history":"pass","rollback_history_increases_risk":"pass","safe_candidate_selected":"pass","deterministic_bridge_output":"pass","journal_tamper_rejected":"pass","duplicate_journal_rejected":"pass","protected_identity_invariant_enforced":"pass","tests_and_rollback_required":"pass","bridge_tamper_detected":"pass","false_project_command_claim_rejected":"pass"},indent=2))
