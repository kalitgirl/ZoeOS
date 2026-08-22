import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.verified_reducer_bridge import VerifiedReducerBridge,VerifiedReducerBridgeError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def entry(cid,outcome,after,lesson,next_step,failed=None,run=262,head="c"*40):
    prov={"repository_full_name":"kalitgirl/ZoeOS","workflow_name":"ZoeOS runtime validation","exact_head_sha":head,"validation_run_id":32319589429+run,"validation_run_number":run,"validation_status":"completed","validation_conclusion":outcome}
    prov["validation_provenance_fingerprint"]=hashlib.sha256(c(prov)).hexdigest()
    e={"schema_version":1,"component_version":"1.21.5.5.19.55.1","record_kind":"zoeos_evolution_outcome_journal_entry","change_id":cid,"component":"Zoe Cognitive Core","from_version":"x","to_version":"y","outcome":outcome,"evidence_quality":1.0,"confidence_before":0.7,"confidence_delta":0.08 if outcome=="success" else -0.15,"confidence_after":after,"tests_run":["validation"],"failed_checks":failed or [],"rollback_performed":False,"lesson":lesson,"next_safe_step":next_step,"validation_provenance":prov,"learning_signal_ready":True,"safe_for_future_proposal_ranking":True,"journal_only":True,"network_action_performed":False,"repository_action_performed":False,"code_modified":False,"project_command_executed":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
    e["evolution_journal_fingerprint"]=hashlib.sha256(c(e)).hexdigest(); return e
def packet():
    entries=[entry("a","success",0.78,"keep exact hashes","continue small",run=262,head="1"*40),entry("b","failure",0.63,"keep exact hashes","continue small",["validation failed"],run=263,head="2"*40),entry("c","success",0.71,"prefer reversible changes","continue small",run=264,head="3"*40)]
    p={"schema_version":1,"component_version":"1.21.5.5.19.55.3","record_kind":"zoeos_verified_evolution_reducer_input","entry_count":len(entries),"entries":entries,"journal_fingerprints":[e["evolution_journal_fingerprint"] for e in entries],"chain_tip_record_hash":"d"*64,"source_store_verified":True,"entry_order_preserved":True,"canonical_entries_unchanged":True,"reducer_ready":True,"read_only":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"code_modified":False}
    p["reducer_input_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p
g=VerifiedReducerBridge()
r=g.reduce(packet(),component_version="1.21.5.5.19.55.4")
assert g.verify(r).ok
assert r["entry_count"]==3 and r["outcomes"]["successes"]==2 and r["outcomes"]["failures"]==1
assert r["confidence"]["trend"]=="declining"
assert r["repeated_lessons"][0]["lesson"]=="keep exact hashes"
assert r["recurring_next_steps"][0]["count"]==3
assert r["failure_clusters"][0]["failed_check"]=="validation failed"
assert r["proposal_risk_signal"]>0
assert r["journal_fingerprints"]==packet()["journal_fingerprints"]
r2=g.reduce(packet(),component_version="1.21.5.5.19.55.4")
assert r2["verified_reducer_output_fingerprint"]==r["verified_reducer_output_fingerprint"]
bad=packet(); bad["entries"][0]["lesson"]="tampered"
try: g.reduce(bad,component_version="1.21.5.5.19.55.4"); raise AssertionError
except VerifiedReducerBridgeError as exc: assert "reducer_input_fingerprint_mismatch" in str(exc)
bad=packet(); bad["journal_fingerprints"]=list(reversed(bad["journal_fingerprints"])); bad.pop("reducer_input_fingerprint"); bad["reducer_input_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: g.reduce(bad,component_version="1.21.5.5.19.55.4"); raise AssertionError
except VerifiedReducerBridgeError as exc: assert "journal_fingerprint_order_mismatch" in str(exc)
bad=packet(); bad["entries"].append(bad["entries"][0]); bad["journal_fingerprints"].append(bad["journal_fingerprints"][0]); bad["entry_count"]=4; bad.pop("reducer_input_fingerprint"); bad["reducer_input_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: g.reduce(bad,component_version="1.21.5.5.19.55.4"); raise AssertionError
except VerifiedReducerBridgeError as exc: assert "duplicate_journal_entry" in str(exc)
changed=dict(r); changed["proposal_risk_signal"]=0
assert "verified_reducer_output_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(r); false["repository_action_performed"]=True; false.pop("verified_reducer_output_fingerprint"); false["verified_reducer_output_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "repository_action_performed_must_be_false" in g.verify(false).reasons
print(json.dumps({"fingerprint_valid_reducer_input_consumed":"pass","source_entries_independently_reverified":"pass","outcome_rates_computed":"pass","confidence_trend_computed":"pass","repeated_lessons_detected":"pass","failure_clusters_detected":"pass","recurring_next_steps_detected":"pass","proposal_risk_signal_computed":"pass","journal_fingerprint_order_preserved":"pass","deterministic_reducer_output":"pass","input_tamper_rejected":"pass","fingerprint_order_drift_rejected":"pass","duplicate_entry_rejected":"pass","output_tamper_detected":"pass","false_repository_action_claim_rejected":"pass"},indent=2))
