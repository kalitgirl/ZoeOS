import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.authorization_bound_history_writer import AuthorizationBoundHistoryWriter,AuthorizationBoundHistoryWriterError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def state():
 s={"schema_version":1,"stable_lineage":[],"failed_learning":[],"held_candidates":[]}; s["state_fingerprint"]=hashlib.sha256(c(s)).hexdigest(); return s
def auth(sfp=None,gen=3):
 a={"schema_version":1,"component_version":"1.21.5.5.14","authorization_kind":"extension_bound_history_append","history_extension_fingerprint":"a"*64,"verified_generation_count":2,"current_latest_generation":2,"requested_generation":gen,"state_fingerprint":sfp or state()["state_fingerprint"],"append_allowed":True,"requires_exact_generation_match":True,"requires_exact_state_fingerprint":True,"requires_writer_revalidation":True,"authorization_is_single_append_scope":True,"authorization_is_evidence_only":True,"file_mutation_performed":False,"repository_action_performed":False,"commands_executed":False,"staging_performed":False,"push_performed":False,"merge_performed":False,"promotion_performed":False,"dedupe_key":"b"*64}
 a["history_append_authorization_fingerprint"]=hashlib.sha256(c(a)).hexdigest(); return a
w=AuthorizationBoundHistoryWriter()
r=w.write(state(),"/tmp/zoe-history",auth(),component_version="1.21.5.5.15")
assert w.verify(r).ok and r["generation"]==3 and r["writer_revalidation_performed"] is True
try: w.write(state(),"/tmp/zoe-history",auth("f"*64),component_version="1.21.5.5.15"); raise AssertionError
except AuthorizationBoundHistoryWriterError as e: assert "authorized_state_fingerprint_mismatch" in str(e)
bad=auth(); bad["requested_generation"]=4
try: w.write(state(),"/tmp/zoe-history",bad,component_version="1.21.5.5.15"); raise AssertionError
except AuthorizationBoundHistoryWriterError as e: assert "history_append_authorization_fingerprint_mismatch" in str(e)
bad=auth(); bad["requires_writer_revalidation"]=False; bad.pop("history_append_authorization_fingerprint"); bad["history_append_authorization_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: w.write(state(),"/tmp/zoe-history",bad,component_version="1.21.5.5.15"); raise AssertionError
except AuthorizationBoundHistoryWriterError as e: assert "requires_writer_revalidation_required" in str(e) or "writer_revalidation_required" in str(e)
changed=dict(r); changed["promotion_performed"]=True
assert "authorization_bound_write_fingerprint_mismatch" in w.verify(changed).reasons
false=dict(r); false["promotion_performed"]=True; false.pop("authorization_bound_write_fingerprint"); false["authorization_bound_write_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "promotion_performed_must_be_false" in w.verify(false).reasons
print(json.dumps({"valid_authorization_revalidated_before_writer":"pass","exact_generation_bound_to_writer":"pass","exact_state_fingerprint_bound_to_writer":"pass","substituted_state_rejected":"pass","tampered_generation_authorization_rejected":"pass","writer_revalidation_flag_required":"pass","receipt_tamper_detected":"pass","false_promotion_claim_rejected":"pass"},indent=2))
