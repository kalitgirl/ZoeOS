import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.proof_bound_stage_readiness_gate import ProofBoundStageReadinessGate

def canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def evidence():
    e={
        'schema_version':1,
        'system_version':'0.98.0',
        'baseline_commit':'7d5797a3acd59600c07e1421358a34ca59ecf083',
        'proof_bound_preflight_provenance_bound':True,
        'proof_bound_preflight_provenance_fingerprint':'a'*64,
        'distinct_recurrence_proof_fingerprint':'b'*64,
        'distinct_recurrence_provenance_fingerprint':'c'*64,
        'distinct_recurrence_unique_outcome_count':2,
        'learned_recipe_fingerprint':'d'*64,
        'sealed_recipe_proposal_id':'sealed-regression',
        'sealed_recipe_fingerprint':'e'*64,
        'catalog_fingerprint':'f'*64,
        'snapshot_fingerprint':'1'*64,
        'plan_fingerprint':'2'*64,
        'touched_files':['tests/regression.py','zoeos_integration/target.py'],
        'required_tests':['compile','smoke'],
        'preflight_ready_to_stage':True,
        'execution_authority':False,
        'claims_executed':False,
        'claims_promoted':False,
    }
    e['evidence_fingerprint']=hashlib.sha256(canonical(e)).hexdigest()
    return e

gate=ProofBoundStageReadinessGate(trusted_test_ids=('compile','smoke'))
base='7d5797a3acd59600c07e1421358a34ca59ecf083'
scope=('tests/regression.py','zoeos_integration/target.py')

ok=gate.validate(evidence(),current_baseline_commit=base,current_snapshot_fingerprint='1'*64,current_scope_paths=scope,expected_preflight_provenance_fingerprint='a'*64)
assert ok.ready_for_trusted_staging
assert ok.proof_bound_preflight_provenance_fingerprint=='a'*64
assert ok.distinct_recurrence_proof_fingerprint=='b'*64
assert ok.execution_authority is False and ok.staging_authority is False and ok.push_authority is False and ok.merge_authority is False and ok.promotion_authority is False

bad=gate.validate(evidence(),current_baseline_commit=base,current_snapshot_fingerprint='1'*64,current_scope_paths=scope,expected_preflight_provenance_fingerprint='9'*64)
assert not bad.ready_for_trusted_staging
assert 'preflight_provenance_fingerprint_mismatch' in bad.reasons

e=evidence(); e['learned_recipe_fingerprint']='8'*64
bad=gate.validate(e,current_baseline_commit=base,current_snapshot_fingerprint='1'*64,current_scope_paths=scope,expected_preflight_provenance_fingerprint='a'*64)
assert 'evidence_fingerprint_mismatch' in bad.reasons

bad=gate.validate(evidence(),current_baseline_commit='other',current_snapshot_fingerprint='1'*64,current_scope_paths=scope,expected_preflight_provenance_fingerprint='a'*64)
assert 'baseline_commit_mismatch' in bad.reasons
bad=gate.validate(evidence(),current_baseline_commit=base,current_snapshot_fingerprint='3'*64,current_scope_paths=scope,expected_preflight_provenance_fingerprint='a'*64)
assert 'snapshot_fingerprint_mismatch' in bad.reasons

bad=gate.validate(evidence(),current_baseline_commit=base,current_snapshot_fingerprint='1'*64,current_scope_paths=('tests/regression.py',),expected_preflight_provenance_fingerprint='a'*64)
assert 'touched_file_not_in_current_scope:zoeos_integration/target.py' in bad.reasons

bad_gate=ProofBoundStageReadinessGate(trusted_test_ids=('compile',))
bad=bad_gate.validate(evidence(),current_baseline_commit=base,current_snapshot_fingerprint='1'*64,current_scope_paths=scope,expected_preflight_provenance_fingerprint='a'*64)
assert 'untrusted_test_id:smoke' in bad.reasons

e=evidence(); e['distinct_recurrence_unique_outcome_count']=1; e.pop('evidence_fingerprint'); e['evidence_fingerprint']=hashlib.sha256(canonical(e)).hexdigest()
bad=gate.validate(e,current_baseline_commit=base,current_snapshot_fingerprint='1'*64,current_scope_paths=scope,expected_preflight_provenance_fingerprint='a'*64)
assert 'minimum_distinct_recurrence_required' in bad.reasons
assert 'insufficient_distinct_factual_recurrence' in bad.reasons

e=evidence(); e['touched_files']=['../outside.py']; e.pop('evidence_fingerprint'); e['evidence_fingerprint']=hashlib.sha256(canonical(e)).hexdigest()
try:
    gate.validate(e,current_baseline_commit=base,current_snapshot_fingerprint='1'*64,current_scope_paths=scope,expected_preflight_provenance_fingerprint='a'*64)
    raise AssertionError('path escape accepted')
except Exception as exc:
    assert str(exc)=='stage_readiness_path_escape'

print(json.dumps({
 'valid_proof_bound_evidence_becomes_stage_ready':'pass',
 'exact_preflight_provenance_required':'pass',
 'tampered_evidence_rejected':'pass',
 'baseline_drift_rejected':'pass',
 'snapshot_drift_rejected':'pass',
 'scope_drift_rejected':'pass',
 'untrusted_test_rejected':'pass',
 'insufficient_recurrence_rejected':'pass',
 'path_escape_rejected':'pass',
 'authority_remains_zero':'pass'
},indent=2))
