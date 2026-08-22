import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.extension_bound_history_append import ExtensionBoundHistoryAppend,ExtensionBoundHistoryAppendError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def prep():
    p={"schema_version":1,"component_version":"1.21.5.5.13",
       "decision_kind":"verified_history_extension_preparation",
       "verified_generation_count":2,
       "verified_generations":[{"generation":1,"sha256":"1"*64,"state_fingerprint":"a"*64},
                               {"generation":2,"sha256":"2"*64,"state_fingerprint":"b"*64}],
       "current_latest_generation":2,"next_generation":3,
       "all_indexed_generations_verified":True,"extension_allowed":True,"preparation_only":True,
       "file_mutation_performed":False,"repository_action_performed":False,"commands_executed":False,
       "staging_performed":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
    p["history_extension_fingerprint"]=hashlib.sha256(c(p)).hexdigest()
    return p
g=ExtensionBoundHistoryAppend(); state_fp="c"*64
a=g.build(prep(),requested_generation=3,state_fingerprint=state_fp,component_version="1.21.5.5.14")
assert g.verify(a).ok and a["append_allowed"] is True and a["file_mutation_performed"] is False
a2=g.build(prep(),requested_generation=3,state_fingerprint=state_fp,component_version="1.21.5.5.14")
assert a2["history_append_authorization_fingerprint"]==a["history_append_authorization_fingerprint"]
try:
    g.build(prep(),requested_generation=4,state_fingerprint=state_fp,component_version="1.21.5.5.14"); raise AssertionError
except ExtensionBoundHistoryAppendError as e: assert "requested_generation_mismatch" in str(e)
bad=prep(); bad["next_generation"]=4
try:
    g.build(bad,requested_generation=4,state_fingerprint=state_fp,component_version="1.21.5.5.14"); raise AssertionError
except ExtensionBoundHistoryAppendError as e: assert "history_extension_fingerprint_mismatch" in str(e)
try:
    g.build(prep(),requested_generation=3,state_fingerprint="short",component_version="1.21.5.5.14"); raise AssertionError
except ExtensionBoundHistoryAppendError as e: assert "state_fingerprint_required" in str(e)
changed=dict(a); changed["requested_generation"]=4
assert "history_append_authorization_fingerprint_mismatch" in g.verify(changed).reasons
bad_auth=dict(a); bad_auth["requested_generation"]=2
bad_auth.pop("history_append_authorization_fingerprint"); bad_auth["history_append_authorization_fingerprint"]=hashlib.sha256(c(bad_auth)).hexdigest()
assert "requested_generation_must_increase" in g.verify(bad_auth).reasons
false_write=dict(a); false_write["file_mutation_performed"]=True
false_write.pop("history_append_authorization_fingerprint"); false_write["history_append_authorization_fingerprint"]=hashlib.sha256(c(false_write)).hexdigest()
assert "file_mutation_performed_must_be_false" in g.verify(false_write).reasons
promoted=dict(a); promoted["promotion_performed"]=True
promoted.pop("history_append_authorization_fingerprint"); promoted["history_append_authorization_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in g.verify(promoted).reasons
print(json.dumps({
"verified_extension_binds_exact_append_generation":"pass",
"authorization_is_deterministic":"pass",
"generation_drift_rejected":"pass",
"tampered_extension_proof_rejected":"pass",
"invalid_state_fingerprint_rejected":"pass",
"authorization_tamper_detected":"pass",
"resealed_nonincreasing_generation_rejected":"pass",
"false_file_mutation_claim_rejected":"pass",
"false_promotion_claim_rejected":"pass"},indent=2))
