import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.learned_evidence_stage_gate import LearnedEvidenceStageGate

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
baseline="54977da09268e6917f5ecd44df57c22d813eb551"
snapshot="b"*64
e={"schema_version":1,"component_version":"0.58.0","baseline_commit":baseline,"proposal_id":"sealed-1","snapshot_fingerprint":snapshot,"plan_fingerprint":"c"*64,"touched_files":["tests/x.py","zoeos_integration/x.py"],"required_tests":["compile","smoke"],"learned_preflight_provenance_bound":True,"learned_preflight_provenance_fingerprint":"d"*64,"original_learned_proposal_id":"learned-1","learned_recipe_fingerprint":"e"*64,"learned_failure_key":"promotion_release_not_observed","catalog_fingerprint":"f"*64,"sealed_recipe_fingerprint":"1"*64,"execution_authority":False,"claims_executed":False,"claims_promoted":False}
e["evidence_fingerprint"]=hashlib.sha256(c(e)).hexdigest()
g=LearnedEvidenceStageGate(trusted_test_ids={"compile","smoke"})
assert g.validate(e,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).ready_for_trusted_staging
assert "baseline_commit_mismatch" in g.validate(e,current_baseline_commit="0"*40,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons
assert "snapshot_fingerprint_mismatch" in g.validate(e,current_baseline_commit=baseline,current_snapshot_fingerprint="8"*64,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons
assert "touched_file_not_in_current_scope:tests/x.py" in g.validate(e,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["zoeos_integration/x.py"]).reasons
assert "untrusted_test_id:smoke" in LearnedEvidenceStageGate(trusted_test_ids={"compile"}).validate(e,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons
tam=dict(e);tam["learned_failure_key"]="changed"
assert "evidence_fingerprint_mismatch" in g.validate(tam,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons
unbound=dict(e);unbound["learned_preflight_provenance_bound"]=False;unbound.pop("evidence_fingerprint");unbound["evidence_fingerprint"]=hashlib.sha256(c(unbound)).hexdigest()
assert "learned_preflight_provenance_bound_required" in g.validate(unbound,current_baseline_commit=baseline,current_snapshot_fingerprint=snapshot,current_scope_paths=["tests/x.py","zoeos_integration/x.py"]).reasons
print("v0.59 smoke: PASS")
