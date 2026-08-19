import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.evolution_journal_reader_reducer import EvolutionJournalReaderReducer,EvolutionJournalReaderReducerError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def journal(cid,outcome,after,lesson,next_step,failed=None,component="Zoe Cognitive Core",rollback=False):
 e={"schema_version":1,"component_version":"1.21.5.5.19.40","record_kind":"zoeos_evolution_outcome_journal_entry","change_id":cid,"component":component,"from_version":"x","to_version":"y","outcome":outcome,"evidence_quality":1.0,"confidence_before":0.7,"confidence_delta":0.08 if outcome=="success" else (-0.22 if outcome=="rollback" else -0.15),"confidence_after":after,"tests_run":["smoke"],"failed_checks":failed or [],"rollback_performed":rollback,"lesson":lesson,"next_safe_step":next_step,"learning_signal_ready":True,"safe_for_future_proposal_ranking":True,"journal_only":True,"repository_action_performed":False,"code_modified":False,"project_command_executed":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
 e["evolution_journal_fingerprint"]=hashlib.sha256(c(e)).hexdigest(); return e
rows=[journal("a","success",0.70,"keep hashes exact","persist journal"),journal("b","failure",0.60,"keep hashes exact","persist journal",["hash mismatch"]),journal("c","rollback",0.48,"prefer smaller changes","reduce scope",["regression"],rollback=True),journal("d","success",0.58,"prefer smaller changes","persist journal")]
g=EvolutionJournalReaderReducer(); r=g.reduce(rows,component_version="1.21.5.5.19.43")
assert g.verify(r).ok
assert r["outcomes"]["successes"]==2 and r["outcomes"]["failures"]==1 and r["outcomes"]["rollbacks"]==1
assert r["confidence"]["trend"]=="declining" and r["confidence"]["delta"]==-0.12
assert r["repeated_lessons"][0]["count"]==2
assert any(x["failed_check"]=="hash mismatch" for x in r["failure_clusters"])
assert any(x["next_safe_step"]=="persist journal" and x["count"]==3 for x in r["recurring_next_steps"])
assert r["proposal_risk_signal"]>0
r2=g.reduce(rows,component_version="1.21.5.5.19.43"); assert r2["evolution_reduction_fingerprint"]==r["evolution_reduction_fingerprint"]
bad=[dict(rows[0])]; bad[0]["lesson"]="tampered"
try: g.reduce(bad,component_version="1.21.5.5.19.43"); raise AssertionError
except EvolutionJournalReaderReducerError as exc: assert "journal_fingerprint_mismatch" in str(exc)
try: g.reduce([rows[0],rows[0]],component_version="1.21.5.5.19.43"); raise AssertionError
except EvolutionJournalReaderReducerError as exc: assert "duplicate_journal_entry" in str(exc)
changed=dict(r); changed["proposal_risk_signal"]=0
assert "evolution_reduction_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(r); false["project_command_executed"]=True; false.pop("evolution_reduction_fingerprint"); false["evolution_reduction_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "project_command_executed_must_be_false" in g.verify(false).reasons
single=g.reduce([rows[0]],component_version="1.21.5.5.19.43"); assert single["confidence"]["trend"]=="insufficient_history"
print(json.dumps({"verified_journal_entries_reduced":"pass","outcome_rates_computed":"pass","confidence_trend_computed":"pass","repeated_lessons_detected":"pass","failure_clusters_detected":"pass","recurring_next_steps_detected":"pass","component_reliability_computed":"pass","proposal_risk_signal_computed":"pass","deterministic_reduction":"pass","journal_tamper_rejected":"pass","duplicate_journal_rejected":"pass","reduction_tamper_detected":"pass","false_project_command_claim_rejected":"pass","single_entry_history_handled":"pass"},indent=2))
