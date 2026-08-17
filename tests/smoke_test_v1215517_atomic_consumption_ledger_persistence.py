import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.atomic_consumption_ledger_persistence import AtomicConsumptionLedgerPersistence,AtomicConsumptionLedgerPersistenceError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def snap():
    entry={"schema_version":1,"component_version":"1.21.5.5.16",
           "record_kind":"single_append_authorization_consumption",
           "history_append_authorization_fingerprint":"a"*64,
           "authorization_bound_write_fingerprint":"b"*64,
           "generation":3,"state_fingerprint":"c"*64,
           "consumed":True,"reusable":False,"consumption_evidence_only":True,
           "file_mutation_performed":False,"repository_action_performed":False,
           "commands_executed":False,"staging_performed":False,"push_performed":False,
           "merge_performed":False,"promotion_performed":False,"dedupe_key":"d"*64,
           "consumption_fingerprint":"e"*64}
    s={"schema_version":1,"capacity":128,"consumed_count":1,"entries":[entry],
       "all_entries_non_reusable":True,"file_mutation_performed":False,
       "repository_action_performed":False,"promotion_performed":False}
    s["consumption_ledger_fingerprint"]=hashlib.sha256(c(s)).hexdigest()
    return s

p=AtomicConsumptionLedgerPersistence()
with tempfile.TemporaryDirectory() as td:
    receipt=p.persist(snap(),Path(td)/"ledger",component_version="1.21.5.5.17")
    assert p.verify_receipt(receipt).ok
    target=Path(receipt["ledger_artifact_path"])
    assert target.exists()
    raw=target.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==receipt["persisted_sha256"]
    parsed=json.loads(raw.decode())
    assert parsed["source_ledger_fingerprint"]==snap()["consumption_ledger_fingerprint"]
    assert p.verify_snapshot(parsed["snapshot"]).ok
    assert not list(target.parent.glob("*.tmp"))

bad=snap(); bad["entries"][0]["reusable"]=True
with tempfile.TemporaryDirectory() as td:
    try:
        p.persist(bad,Path(td)/"ledger",component_version="1.21.5.5.17"); raise AssertionError
    except AtomicConsumptionLedgerPersistenceError as e:
        assert "consumption_ledger_fingerprint_mismatch" in str(e) or "reusable_must_be_false" in str(e)

with tempfile.TemporaryDirectory() as td:
    try:
        p.persist(snap(),Path(td)/"zoeos_integration",component_version="1.21.5.5.17"); raise AssertionError
    except AtomicConsumptionLedgerPersistenceError as e:
        assert "ledger_root_must_be_dedicated" in str(e)

with tempfile.TemporaryDirectory() as td:
    root=Path(td)/"ledger"
    r1=p.persist(snap(),root,component_version="1.21.5.5.17")
    s2=snap()
    e2=dict(s2["entries"][0]); e2["history_append_authorization_fingerprint"]="f"*64
    s2["entries"].append(e2); s2["consumed_count"]=2
    m=dict(s2); m.pop("consumption_ledger_fingerprint")
    s2["consumption_ledger_fingerprint"]=hashlib.sha256(c(m)).hexdigest()
    r2=p.persist(s2,root,component_version="1.21.5.5.17")
    assert r1["persisted_sha256"]!=r2["persisted_sha256"]
    assert r2["consumed_count"]==2

changed=dict(receipt); changed["promotion_performed"]=True
assert "ledger_persistence_receipt_fingerprint_mismatch" in p.verify_receipt(changed).reasons

false=dict(receipt); false["repository_action_performed"]=True
false.pop("ledger_persistence_receipt_fingerprint")
false["ledger_persistence_receipt_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "repository_action_performed_must_be_false" in p.verify_receipt(false).reasons

promoted=dict(receipt); promoted["promotion_performed"]=True
promoted.pop("ledger_persistence_receipt_fingerprint")
promoted["ledger_persistence_receipt_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in p.verify_receipt(promoted).reasons

print(json.dumps({
"valid_consumption_ledger_persists_atomically":"pass",
"persisted_checksum_and_snapshot_reverify":"pass",
"temporary_file_cleanup":"pass",
"tampered_or_reusable_entry_rejected":"pass",
"unsafe_target_directory_rejected":"pass",
"atomic_ledger_replacement_preserves_latest_snapshot":"pass",
"receipt_tamper_detected":"pass",
"false_repository_action_rejected":"pass",
"false_promotion_claim_rejected":"pass"
},indent=2))
