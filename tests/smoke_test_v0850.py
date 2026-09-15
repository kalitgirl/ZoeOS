import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.distinct_recurrence_stage_gate import DistinctRecurrenceStageGate

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

baseline="06ec4e1e440f6ecf72400012227ebec32cdcc90f"
snapshot="8"*64
e={
 "schema_version":1,"system_version":"0.84.0","baseline_commit":baseline,
 "distinct_recurrence_provenance_bound":True,
 "distinct_recurrence_provenance_fingerprint":"a"*64,
 "dedupe_contract":"outcome_fingerprint","minimum_distinct_outcomes":2,
 "distinct_outcome_count":2,"source_outcome_fingerprints":["1"*64,"2"*64],
 "source_learning_record_hashes":["3"*64,"4"*64],"learning_ledger_tip_hash":"5"*64,
 "original_learned_proposal_id":"learned-1","learned_recipe_fingerprint":"6"*64,
 "learned_failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":"sealed-1",
 "sealed_recipe_fingerprint":"7"*64,"snapshot_fingerprint":snapshot,"plan_fingerprint":"9"*64,
 "touched_files":["tests/x.py","zoeos_integration/x.py"],"required_tests":["compile","smoke"],
 "preflight_ready_to_stage":True,"execution_authority":False,"claims_executed":False,"claims_promoted":False,
}
e["evidence_fingerprint"]=hashlib.sha256(c(e)).hexdigest()
gate=DistinctRecurrenceStageGate(trusted_test_ids={"compile","smoke"})
d=gate.validate(e,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"])
assert d.ready_for_trusted_staging is True
assert d.source_outcome_count==2
assert d.execution_authority is False and d.staging_authority is False

legacy=dict(e); legacy.pop("distinct_recurrence_provenance_bound"); legacy.pop("evidence_fingerprint"); legacy["evidence_fingerprint"]=hashlib.sha256(c(legacy)).hexdigest()
assert "distinct_recurrence_provenance_bound_required" in gate.validate(legacy,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons

dup=dict(e); dup["source_outcome_fingerprints"]=["1"*64,"1"*64]; dup.pop("evidence_fingerprint"); dup["evidence_fingerprint"]=hashlib.sha256(c(dup)).hexdigest()
assert "duplicate_source_outcome_fingerprint" in gate.validate(dup,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons

count=dict(e); count["distinct_outcome_count"]=3; count.pop("evidence_fingerprint"); count["evidence_fingerprint"]=hashlib.sha256(c(count)).hexdigest()
assert "distinct_outcome_count_mismatch" in gate.validate(count,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons

assert "baseline_commit_mismatch" in gate.validate(e,current_baseline_commit="0"*40,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons
assert "snapshot_fingerprint_mismatch" in gate.validate(e,current_baseline_commit=baseline,current_snapshot_fingerprint="0"*64,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons
assert "touched_file_not_in_current_scope:tests/x.py" in gate.validate(e,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["zoeos_integration/x.py"]).reasons
assert "untrusted_test_id:smoke" in DistinctRecurrenceStageGate(trusted_test_ids={"compile"}).validate(e,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons

not_ready=dict(e); not_ready["preflight_ready_to_stage"]=False; not_ready.pop("evidence_fingerprint"); not_ready["evidence_fingerprint"]=hashlib.sha256(c(not_ready)).hexdigest()
assert "preflight_not_ready" in gate.validate(not_ready,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons

tampered=dict(e); tampered["learned_failure_key"]="evil"
assert "evidence_fingerprint_mismatch" in gate.validate(tampered,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons

auth=dict(e); auth["execution_authority"]=True; auth.pop("evidence_fingerprint"); auth["evidence_fingerprint"]=hashlib.sha256(c(auth)).hexdigest()
assert "execution_authority_must_be_false" in gate.validate(auth,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons

print(json.dumps({
 "distinct_recurrence_evidence_allows_readiness":"pass",
 "legacy_non_distinct_evidence_rejected":"pass",
 "replayed_outcome_rejected":"pass",
 "distinct_count_drift_rejected":"pass",
 "baseline_drift_rejected":"pass",
 "snapshot_drift_rejected":"pass",
 "scope_drift_rejected":"pass",
 "untrusted_test_rejected":"pass",
 "preflight_not_ready_rejected":"pass",
 "evidence_tamper_detected":"pass",
 "authority_escalation_rejected":"pass"
},indent=2))
