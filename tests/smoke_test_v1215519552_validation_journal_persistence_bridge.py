import hashlib, json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from zoeos_integration.validation_journal_persistence_bridge import ValidationJournalPersistenceBridge, ValidationJournalPersistenceBridgeError

def c(v): return json.dumps(v, sort_keys=True, separators=(",", ":")).encode()
def entry(cid, run=260, head="746b72aabe21435568a49c628183d51481cd9f13"):
    p={"repository_full_name":"kalitgirl/ZoeOS","workflow_name":"ZoeOS runtime validation","exact_head_sha":head,"validation_run_id":32307196860+run,"validation_run_number":run,"validation_status":"completed","validation_conclusion":"success"}; p["validation_provenance_fingerprint"]=hashlib.sha256(c(p)).hexdigest()
    e={"schema_version":1,"component_version":"1.21.5.5.19.55.1","record_kind":"zoeos_evolution_outcome_journal_entry","change_id":cid,"component":"Zoe Cognitive Core","from_version":"1","to_version":"2","outcome":"success","evidence_quality":1.0,"confidence_before":0.7,"confidence_delta":0.08,"confidence_after":0.78,"tests_run":["validation"],"failed_checks":[],"rollback_performed":False,"lesson":"passed","next_safe_step":"persist","validation_provenance":p,"learning_signal_ready":True,"safe_for_future_proposal_ranking":True,"journal_only":True,"network_action_performed":False,"repository_action_performed":False,"code_modified":False,"project_command_executed":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}; e["evolution_journal_fingerprint"]=hashlib.sha256(c(e)).hexdigest(); return e

g=ValidationJournalPersistenceBridge()
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"j.jsonl"; r1=g.append(p,entry("a")); r2=g.append(p,entry("b",261,"1"*40)); assert g.verify_store(p).ok; assert r1["sequence"]==1 and r2["sequence"]==2 and r2["proposal_reducer_input_ready"] is True; rows=p.read_text().splitlines(); assert json.loads(rows[1])["previous_record_hash"]==json.loads(rows[0])["record_hash"]
    try: g.append(p,entry("a")); raise AssertionError
    except ValidationJournalPersistenceBridgeError as exc: assert "duplicate_journal_entry" in str(exc)
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"j.jsonl"; g.append(p,entry("a")); rows=p.read_text().splitlines(); x=json.loads(rows[0]); x["entry"]["lesson"]="tampered"; rows[0]=json.dumps(x,sort_keys=True,separators=(",",":")); p.write_text("\n".join(rows)+"\n"); assert not g.verify_store(p).ok
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"j.jsonl"; bad=entry("x"); bad["validation_provenance"]["validation_run_number"]=999; bad.pop("evolution_journal_fingerprint"); bad["evolution_journal_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
    try: g.append(p,bad); raise AssertionError
    except ValidationJournalPersistenceBridgeError as exc: assert "validation_provenance_fingerprint_mismatch" in str(exc)
print(json.dumps({"valid_validation_entry_persisted":"pass","append_only_hash_chain_verified":"pass","exact_head_provenance_preserved":"pass","workflow_run_identity_preserved":"pass","duplicate_entry_rejected":"pass","stored_entry_tamper_detected":"pass","provenance_tamper_rejected":"pass","reducer_input_readiness_emitted":"pass"},indent=2))
