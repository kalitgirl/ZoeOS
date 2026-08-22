import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.single_append_consumption_ledger import SingleAppendConsumptionLedger,SingleAppendConsumptionLedgerError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def auth(gen=3,state_fp="b"*64):
    a={"schema_version":1,"component_version":"1.21.5.5.14","authorization_kind":"extension_bound_history_append","history_extension_fingerprint":"a"*64,"verified_generation_count":2,"current_latest_generation":2,"requested_generation":gen,"state_fingerprint":state_fp,"append_allowed":True,"requires_exact_generation_match":True,"requires_exact_state_fingerprint":True,"requires_writer_revalidation":True,"authorization_is_single_append_scope":True,"authorization_is_evidence_only":True,"file_mutation_performed":False,"repository_action_performed":False,"commands_executed":False,"staging_performed":False,"push_performed":False,"merge_performed":False,"promotion_performed":False,"dedupe_key":"c"*64}
    a["history_append_authorization_fingerprint"]=hashlib.sha256(c(a)).hexdigest(); return a

def receipt(a):
    r={"schema_version":1,"component_version":"1.21.5.5.15","operation_kind":"authorization_bound_history_write","history_append_authorization_fingerprint":a["history_append_authorization_fingerprint"],"history_extension_fingerprint":a["history_extension_fingerprint"],"generation":a["requested_generation"],"state_fingerprint":a["state_fingerprint"],"writer_receipt_fingerprint":"d"*64,"writer_revalidation_performed":True,"authorization_generation_matched":True,"authorization_state_fingerprint_matched":True,"bounded_writer_completed":True,"file_mutation_scope":"dedicated_state_history_only","repository_action_performed":False,"git_command_executed":False,"staging_performed":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
    r["authorization_bound_write_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r

ledger=SingleAppendConsumptionLedger(capacity=2)
a=auth(); r=receipt(a)
e=ledger.consume(a,r,component_version="1.21.5.5.16")
assert e["consumed"] is True and e["reusable"] is False and e["generation"]==3
snap=ledger.snapshot(); assert ledger.verify_snapshot(snap).ok and snap["consumed_count"]==1
try:
    ledger.consume(a,r,component_version="1.21.5.5.16"); raise AssertionError
except SingleAppendConsumptionLedgerError as x: assert "authorization_already_consumed" in str(x)

bad=receipt(a); bad["history_append_authorization_fingerprint"]="f"*64; bad.pop("authorization_bound_write_fingerprint"); bad["authorization_bound_write_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    SingleAppendConsumptionLedger().consume(a,bad,component_version="1.21.5.5.16"); raise AssertionError
except SingleAppendConsumptionLedgerError as x: assert "writer_receipt_authorization_mismatch" in str(x)

bad=receipt(a); bad["generation"]=4; bad.pop("authorization_bound_write_fingerprint"); bad["authorization_bound_write_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    SingleAppendConsumptionLedger().consume(a,bad,component_version="1.21.5.5.16"); raise AssertionError
except SingleAppendConsumptionLedgerError as x: assert "writer_receipt_generation_mismatch" in str(x)

bad=receipt(a); bad["state_fingerprint"]="e"*64; bad.pop("authorization_bound_write_fingerprint"); bad["authorization_bound_write_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    SingleAppendConsumptionLedger().consume(a,bad,component_version="1.21.5.5.16"); raise AssertionError
except SingleAppendConsumptionLedgerError as x: assert "writer_receipt_state_fingerprint_mismatch" in str(x)

bad_a=auth(); bad_a["requested_generation"]=4
try:
    SingleAppendConsumptionLedger().consume(bad_a,receipt(auth()),component_version="1.21.5.5.16"); raise AssertionError
except SingleAppendConsumptionLedgerError as x: assert "history_append_authorization_fingerprint_mismatch" in str(x)

bad=receipt(a); bad["bounded_writer_completed"]=False
try:
    SingleAppendConsumptionLedger().consume(a,bad,component_version="1.21.5.5.16"); raise AssertionError
except SingleAppendConsumptionLedgerError as x: assert "authorization_bound_write_fingerprint_mismatch" in str(x)

l=SingleAppendConsumptionLedger(capacity=1); l.consume(a,r,component_version="1.21.5.5.16")
a2=auth(4,"9"*64); r2=receipt(a2)
try:
    l.consume(a2,r2,component_version="1.21.5.5.16"); raise AssertionError
except SingleAppendConsumptionLedgerError as x: assert "consumption_ledger_capacity_reached" in str(x)

changed=dict(snap); changed["promotion_performed"]=True
assert "consumption_ledger_fingerprint_mismatch" in ledger.verify_snapshot(changed).reasons
false=dict(snap); false["promotion_performed"]=True; false.pop("consumption_ledger_fingerprint"); false["consumption_ledger_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "promotion_performed_must_be_false" in ledger.verify_snapshot(false).reasons

print(json.dumps({"matching_writer_receipt_consumes_authorization":"pass","consumed_authorization_becomes_non_reusable":"pass","authorization_replay_rejected":"pass","writer_authorization_mismatch_rejected":"pass","generation_substitution_rejected":"pass","state_substitution_rejected":"pass","tampered_authorization_or_writer_receipt_rejected":"pass","ledger_capacity_fails_closed":"pass","snapshot_tamper_detected":"pass","false_promotion_claim_rejected":"pass"},indent=2))
