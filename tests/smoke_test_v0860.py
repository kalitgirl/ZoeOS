import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.distinct_recurrence_staging_request import DistinctRecurrenceTrustedStagingRequest,DistinctRecurrenceStagingRequestError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
baseline="f5914fd4a402d9056d7ad8a8c171aebda2a76fcf"
e={"schema_version":1,"system_version":"0.84.0","baseline_commit":baseline,
"distinct_recurrence_provenance_bound":True,"distinct_recurrence_provenance_fingerprint":"a"*64,
"dedupe_contract":"outcome_fingerprint","minimum_distinct_outcomes":2,"distinct_outcome_count":2,
"source_outcome_fingerprints":["1"*64,"2"*64],"source_learning_record_hashes":["3"*64,"4"*64],
"learning_ledger_tip_hash":"5"*64,"original_learned_proposal_id":"learned-1","learned_recipe_fingerprint":"6"*64,
"learned_failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":"sealed-1","sealed_recipe_fingerprint":"7"*64,
"snapshot_fingerprint":"8"*64,"plan_fingerprint":"9"*64,"touched_files":["tests/x.py","zoeos_integration/x.py"],
"required_tests":["compile","smoke"],"preflight_ready_to_stage":True,"execution_authority":False,"claims_executed":False,"claims_promoted":False}
e["evidence_fingerprint"]=hashlib.sha256(c(e)).hexdigest()
d={"ready_for_trusted_staging":True,"reasons":[],"evidence_fingerprint":e["evidence_fingerprint"],
"distinct_recurrence_provenance_fingerprint":"a"*64,"baseline_commit":baseline,"source_outcome_count":2,
"touched_files":("tests/x.py","zoeos_integration/x.py"),"required_tests":("compile","smoke"),"execution_authority":False,"staging_authority":False}
b=DistinctRecurrenceTrustedStagingRequest(); r=b.build(d,e,target_branch="agent/cognitive-v0.86-distinct-recurrence-staging-request",component_version="0.86.0")
assert b.verify(r).ok
assert r["source_outcome_fingerprints"]==["1"*64,"2"*64]
assert r["distinct_recurrence_provenance_fingerprint"]=="a"*64
assert r["claims_staged"] is False and r["promotion_authority"] is False

for mutate,reason in [
 ({"ready_for_trusted_staging":False},"stage_decision_not_ready"),
 ({"evidence_fingerprint":"0"*64},"decision_evidence_fingerprint_mismatch"),
 ({"distinct_recurrence_provenance_fingerprint":"0"*64},"decision_provenance_fingerprint_mismatch"),
 ({"source_outcome_count":3},"decision_source_outcome_count_mismatch")]:
 x=dict(d); x.update(mutate)
 try:b.build(x,e,target_branch="x",component_version="0.86.0");raise AssertionError
 except DistinctRecurrenceStagingRequestError as exc: assert reason in str(exc)

dup=json.loads(json.dumps(e)); dup["source_outcome_fingerprints"]=["1"*64,"1"*64]; dup.pop("evidence_fingerprint"); dup["evidence_fingerprint"]=hashlib.sha256(c(dup)).hexdigest()
try:b.build(d,dup,target_branch="x",component_version="0.86.0");raise AssertionError
except DistinctRecurrenceStagingRequestError as exc: assert "duplicate_source_outcome_fingerprint" in str(exc)

tam=dict(e); tam["learned_failure_key"]="evil"
try:b.build(d,tam,target_branch="x",component_version="0.86.0");raise AssertionError
except DistinctRecurrenceStagingRequestError as exc: assert "evidence_fingerprint_mismatch" in str(exc)

auth=dict(r); auth["staging_authority"]=True; auth.pop("request_fingerprint"); auth["request_fingerprint"]=hashlib.sha256(c(auth)).hexdigest()
assert "staging_authority_must_be_false" in b.verify(auth).reasons
print(json.dumps({"passing_v085_decision_builds_request":"pass","distinct_recurrence_lineage_preserved":"pass","blocked_decision_rejected":"pass","evidence_identity_drift_rejected":"pass","provenance_identity_drift_rejected":"pass","source_count_drift_rejected":"pass","replayed_outcomes_rejected":"pass","tampered_evidence_rejected":"pass","authority_escalation_rejected":"pass","non_executable_request":"pass"},indent=2))
