import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.persisted_ledger_authorization_gate import PersistedLedgerAuthorizationGate,PersistedLedgerAuthorizationGateError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def artifact(consumed=None):
    consumed=consumed or []
    entries=[{"history_append_authorization_fingerprint":a,"consumed":True,"reusable":False} for a in consumed]
    snap={"schema_version":1,"capacity":128,"consumed_count":len(entries),"entries":entries,
          "all_entries_non_reusable":True,"file_mutation_performed":False,
          "repository_action_performed":False,"promotion_performed":False}
    snap["consumption_ledger_fingerprint"]=hashlib.sha256(c(snap)).hexdigest()
    art={"schema_version":1,"component_version":"1.21.5.5.17","artifact_kind":"single_append_consumption_ledger",
         "snapshot":snap,"source_ledger_fingerprint":snap["consumption_ledger_fingerprint"],
         "atomic_replace_required":True,"checksum_verification_required":True,
         "repository_action_allowed":False,"promotion_allowed":False}
    return (json.dumps(art,sort_keys=True,indent=2)+"\n").encode()
g=PersistedLedgerAuthorizationGate(); NEW="a"*64; OLD="b"*64
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"single_append_consumption_ledger.json"; raw=artifact([OLD]); p.write_bytes(raw)
    permit=g.inspect(p,expected_sha256=hashlib.sha256(raw).hexdigest(),authorization_fingerprint=NEW,component_version="1.21.5.5.18")
    assert g.verify(permit).ok and permit["authorization_issue_permitted"] is True
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"single_append_consumption_ledger.json"; raw=artifact([OLD]); p.write_bytes(raw)
    try: g.inspect(p,expected_sha256=hashlib.sha256(raw).hexdigest(),authorization_fingerprint=OLD,component_version="1.21.5.5.18"); raise AssertionError
    except PersistedLedgerAuthorizationGateError as e: assert "authorization_already_consumed" in str(e)
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"single_append_consumption_ledger.json"; raw=artifact(); p.write_bytes(raw)
    try: g.inspect(p,expected_sha256="0"*64,authorization_fingerprint=NEW,component_version="1.21.5.5.18"); raise AssertionError
    except PersistedLedgerAuthorizationGateError as e: assert "ledger_artifact_checksum_mismatch" in str(e)
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"single_append_consumption_ledger.json"; raw=b"{bad}\n"; p.write_bytes(raw)
    try: g.inspect(p,expected_sha256=hashlib.sha256(raw).hexdigest(),authorization_fingerprint=NEW,component_version="1.21.5.5.18"); raise AssertionError
    except PersistedLedgerAuthorizationGateError as e: assert "ledger_artifact_json_invalid" in str(e)
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"single_append_consumption_ledger.json"; raw=artifact(); art=json.loads(raw); art["snapshot"]["consumed_count"]=99
    bad=(json.dumps(art,sort_keys=True,indent=2)+"\n").encode(); p.write_bytes(bad)
    try: g.inspect(p,expected_sha256=hashlib.sha256(bad).hexdigest(),authorization_fingerprint=NEW,component_version="1.21.5.5.18"); raise AssertionError
    except PersistedLedgerAuthorizationGateError as e: assert "consumption_ledger_fingerprint_mismatch" in str(e) or "consumed_count_mismatch" in str(e)
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"wrong.json"; raw=artifact(); p.write_bytes(raw)
    try: g.inspect(p,expected_sha256=hashlib.sha256(raw).hexdigest(),authorization_fingerprint=NEW,component_version="1.21.5.5.18"); raise AssertionError
    except PersistedLedgerAuthorizationGateError as e: assert "ledger_artifact_name_mismatch" in str(e)
changed=dict(permit); changed["promotion_performed"]=True
assert "authorization_gate_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(permit); false["repository_action_performed"]=True; false.pop("authorization_gate_fingerprint"); false["authorization_gate_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "repository_action_performed_must_be_false" in g.verify(false).reasons
promoted=dict(permit); promoted["promotion_performed"]=True; promoted.pop("authorization_gate_fingerprint"); promoted["authorization_gate_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in g.verify(promoted).reasons
print(json.dumps({
"unconsumed_authorization_permitted_from_persisted_ledger":"pass",
"consumed_authorization_rejected_after_restart":"pass",
"ledger_checksum_mismatch_rejected":"pass",
"invalid_ledger_json_rejected":"pass",
"tampered_ledger_snapshot_rejected":"pass",
"wrong_ledger_artifact_name_rejected":"pass",
"decision_tamper_detected":"pass",
"false_repository_action_claim_rejected":"pass",
"false_promotion_claim_rejected":"pass"},indent=2))
