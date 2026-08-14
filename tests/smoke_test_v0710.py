import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.outcome_aware_stage_gate import OutcomeAwareStageGate

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
baseline="1b017d0733d49352c49c9d50c1ac4721416fbe02"; snapshot="a"*64
e={"schema_version":1,"system_version":"0.70.0","baseline_commit":baseline,"proposal_id":"sealed-1","snapshot_fingerprint":snapshot,"plan_fingerprint":"b"*64,"touched_files":["tests/x.py","zoeos_integration/x.py"],"required_tests":["compile","smoke"],"preflight_ready_to_stage":True,"execution_authority":False,"claims_executed":False,"claims_promoted":False,"outcome_preflight_provenance_bound":True,"outcome_preflight_provenance_fingerprint":"c"*64,"original_learned_proposal_id":"learned-1","learned_recipe_fingerprint":"d"*64,"learned_failure_key":"promotion_release_not_observed","catalog_fingerprint":"e"*64,"sealed_recipe_fingerprint":"f"*64}
e["evidence_fingerprint"]=hashlib.sha256(c(e)).hexdigest()
g=OutcomeAwareStageGate(trusted_test_ids={"compile","smoke"})
assert g.validate(e,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).ready_for_trusted_staging
bad=dict(e); bad["outcome_preflight_provenance_bound"]=False; bad.pop("evidence_fingerprint"); bad["evidence_fingerprint"]=hashlib.sha256(c(bad)).hexdigest(); assert "outcome_preflight_provenance_bound_required" in g.validate(bad,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons
assert "baseline_commit_mismatch" in g.validate(e,current_baseline_commit="0"*40,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons
assert "snapshot_fingerprint_mismatch" in g.validate(e,current_baseline_commit=baseline,current_snapshot_fingerprint="9"*64,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons
assert "touched_file_not_in_current_scope:tests/x.py" in g.validate(e,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["zoeos_integration/x.py"]).reasons
assert "untrusted_test_id:smoke" in OutcomeAwareStageGate(trusted_test_ids={"compile"}).validate(e,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons
tam=dict(e); tam["learned_failure_key"]="evil"; assert "evidence_fingerprint_mismatch" in g.validate(tam,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons
print("v0.71 smoke: PASS")
