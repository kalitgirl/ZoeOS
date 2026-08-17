import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.restart_safe_append_authorization import RestartSafeAppendAuthorization,RestartSafeAppendAuthorizationError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def ext():
 p={"schema_version":1,"component_version":"1.21.5.5.13","verified_generation_count":2,"verified_generations":[],"current_latest_generation":2,"next_generation":3,"all_indexed_generations_verified":True,"extension_allowed":True,"preparation_only":True,"file_mutation_performed":False,"repository_action_performed":False,"commands_executed":False,"staging_performed":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}; p["history_extension_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); return p
STATE="c"*64
def candidate_fp(): return hashlib.sha256(c({"history_extension_fingerprint":ext()["history_extension_fingerprint"],"requested_generation":3,"state_fingerprint":STATE})).hexdigest()
def gate(auth_fp=None):
 g={"schema_version":1,"component_version":"1.21.5.5.18","decision_kind":"persisted_consumption_ledger_authorization_gate","ledger_artifact_sha256":"a"*64,"consumption_ledger_fingerprint":"b"*64,"authorization_fingerprint":auth_fp or candidate_fp(),"consumed_count":1,"authorization_is_unconsumed":True,"persisted_ledger_verified":True,"authorization_issue_permitted":True,"decision_advisory_only":True,"file_mutation_performed":False,"repository_action_performed":False,"commands_executed":False,"promotion_performed":False}; g["authorization_gate_fingerprint"]=hashlib.sha256(c(g)).hexdigest(); return g
b=RestartSafeAppendAuthorization(); a=b.build(ext(),gate(),state_fingerprint=STATE,component_version="1.21.5.5.19"); assert b.verify(a).ok and a["persisted_replay_protection_verified"] is True and a["requested_generation"]==3
a2=b.build(ext(),gate(),state_fingerprint=STATE,component_version="1.21.5.5.19"); assert a2["restart_safe_append_authorization_fingerprint"]==a["restart_safe_append_authorization_fingerprint"]
try: b.build(ext(),gate("f"*64),state_fingerprint=STATE,component_version="1.21.5.5.19"); raise AssertionError
except RestartSafeAppendAuthorizationError as e: assert "persisted_gate_authorization_identity_mismatch" in str(e)
bad=gate(); bad["authorization_is_unconsumed"]=False
try: b.build(ext(),bad,state_fingerprint=STATE,component_version="1.21.5.5.19"); raise AssertionError
except RestartSafeAppendAuthorizationError as e: assert "authorization_gate_fingerprint_mismatch" in str(e) or "authorization_is_unconsumed_required" in str(e)
badext=ext(); badext["next_generation"]=4
try: b.build(badext,gate(),state_fingerprint=STATE,component_version="1.21.5.5.19"); raise AssertionError
except RestartSafeAppendAuthorizationError as e: assert "history_extension_fingerprint_mismatch" in str(e)
changed=dict(a); changed["promotion_performed"]=True; assert "restart_safe_append_authorization_fingerprint_mismatch" in b.verify(changed).reasons
false=dict(a); false["promotion_performed"]=True; false.pop("restart_safe_append_authorization_fingerprint"); false["restart_safe_append_authorization_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "promotion_performed_must_be_false" in b.verify(false).reasons
print(json.dumps({"verified_history_and_persisted_ledger_are_both_required":"pass","authorization_is_deterministic":"pass","persisted_gate_identity_mismatch_rejected":"pass","consumed_or_tampered_gate_rejected":"pass","tampered_history_extension_rejected":"pass","authorization_tamper_detected":"pass","false_promotion_claim_rejected":"pass"},indent=2))
