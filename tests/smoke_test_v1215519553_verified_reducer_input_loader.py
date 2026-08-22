import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.verified_reducer_input_loader import VerifiedReducerInputLoader,VerifiedReducerInputLoaderError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def entry(cid,run,head,outcome="success"):
    prov={"repository_full_name":"kalitgirl/ZoeOS","workflow_name":"ZoeOS runtime validation","exact_head_sha":head,"validation_run_id":32000000000+run,"validation_run_number":run,"validation_status":"completed","validation_conclusion":outcome}; prov["validation_provenance_fingerprint"]=hashlib.sha256(c(prov)).hexdigest()
    e={"schema_version":1,"component_version":"1.21.5.5.19.55.1","record_kind":"zoeos_evolution_outcome_journal_entry","change_id":cid,"component":"Zoe Cognitive Core","from_version":"1","to_version":"2","outcome":outcome,"evidence_quality":1.0,"confidence_before":0.7,"confidence_delta":0.08 if outcome=="success" else -0.15,"confidence_after":0.78 if outcome=="success" else 0.55,"tests_run":["validation"],"failed_checks":[] if outcome=="success" else ["validation failed"],"rollback_performed":False,"lesson":"learn","next_safe_step":"continue","validation_provenance":prov,"learning_signal_ready":True,"safe_for_future_proposal_ranking":True,"journal_only":True,"network_action_performed":False,"repository_action_performed":False,"code_modified":False,"project_command_executed":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}; e["evolution_journal_fingerprint"]=hashlib.sha256(c(e)).hexdigest(); return e
def write_store(path,entries):
    prev="0"*64; rows=[]
    for i,e in enumerate(entries,1):
        prov=e["validation_provenance"]; r={"schema_version":1,"record_kind":"zoeos_validation_journal_persistence_record","sequence":i,"previous_record_hash":prev,"entry":e,"exact_head_sha":prov["exact_head_sha"],"validation_run_id":prov["validation_run_id"],"validation_run_number":prov["validation_run_number"]}; r["record_hash"]=hashlib.sha256(c(r)).hexdigest(); prev=r["record_hash"]; rows.append(r)
    Path(path).write_text("\n".join(json.dumps(r,sort_keys=True,separators=(",",":")) for r in rows)+"\n")
g=VerifiedReducerInputLoader()
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"journal.jsonl"; src=[entry("a",260,"1"*40),entry("b",261,"2"*40,"failure")]; write_store(p,src); assert g.verify_store(p).ok; out=g.load(p,component_version="1.21.5.5.19.55.3"); assert g.verify_reducer_input(out).ok; assert out["entries"]==src; assert out["journal_fingerprints"]==[x["evolution_journal_fingerprint"] for x in src]; assert g.load(p,component_version="1.21.5.5.19.55.3")["reducer_input_fingerprint"]==out["reducer_input_fingerprint"]
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"journal.jsonl"; src=[entry("a",260,"1"*40)]; write_store(p,src); r=json.loads(p.read_text()); r["exact_head_sha"]="9"*40; r.pop("record_hash"); r["record_hash"]=hashlib.sha256(c(r)).hexdigest(); p.write_text(json.dumps(r,sort_keys=True,separators=(",",":"))+"\n"); assert not g.verify_store(p).ok
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"journal.jsonl"; src=[entry("a",260,"1"*40)]; write_store(p,src); r=json.loads(p.read_text()); r["entry"]["lesson"]="tampered"; p.write_text(json.dumps(r,sort_keys=True,separators=(",",":"))+"\n"); assert not g.verify_store(p).ok
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"missing.jsonl"
    try: g.load(p,component_version="1.21.5.5.19.55.3"); raise AssertionError
    except VerifiedReducerInputLoaderError as e: assert "store_missing" in str(e)
changed=dict(out); changed["entry_count"]=99; assert "reducer_input_fingerprint_mismatch" in g.verify_reducer_input(changed).reasons
false=dict(out); false["repository_action_performed"]=True; false.pop("reducer_input_fingerprint"); false["reducer_input_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "repository_action_performed_must_be_false" in g.verify_reducer_input(false).reasons
print(json.dumps({"verified_chain_loaded":"pass","canonical_entry_order_preserved":"pass","canonical_entries_unchanged":"pass","journal_fingerprints_preserved":"pass","deterministic_reducer_input":"pass","record_provenance_mismatch_rejected":"pass","journal_entry_tamper_detected":"pass","missing_store_rejected":"pass","reducer_input_tamper_detected":"pass","false_repository_action_claim_rejected":"pass"},indent=2))
