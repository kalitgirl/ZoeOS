import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.learned_evidence_stage_gate import LearnedEvidenceStageDecision
from zoeos_integration.learned_trusted_staging_request import (
    LearnedTrustedStagingRequest,
    LearnedTrustedStagingRequestError,
)

def canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

baseline="6a3547541e7caedc27e7aee4672597e343b4f542"
evidence={
    "schema_version":1,
    "component_version":"0.59.0",
    "baseline_commit":baseline,
    "proposal_id":"sealed-1",
    "snapshot_fingerprint":"a"*64,
    "plan_fingerprint":"b"*64,
    "touched_files":["tests/x.py","zoeos_integration/x.py"],
    "required_tests":["compile","smoke"],
    "learned_preflight_provenance_bound":True,
    "learned_preflight_provenance_fingerprint":"c"*64,
    "original_learned_proposal_id":"learned-1",
    "learned_recipe_fingerprint":"d"*64,
    "learned_failure_key":"promotion_release_not_observed",
    "catalog_fingerprint":"e"*64,
    "sealed_recipe_fingerprint":"f"*64,
    "execution_authority":False,
    "claims_executed":False,
    "claims_promoted":False,
}
evidence["evidence_fingerprint"]=hashlib.sha256(canonical(evidence)).hexdigest()

decision=LearnedEvidenceStageDecision(
    ready_for_trusted_staging=True,
    reasons=(),
    evidence_fingerprint=evidence["evidence_fingerprint"],
    learned_preflight_provenance_fingerprint=evidence["learned_preflight_provenance_fingerprint"],
    baseline_commit=baseline,
    touched_files=tuple(sorted(evidence["touched_files"])),
    required_tests=tuple(sorted(evidence["required_tests"])),
    execution_authority=False,
)

builder=LearnedTrustedStagingRequest(trusted_test_ids={"compile","smoke"})
request=builder.build(
    decision,
    evidence,
    target_branch="agent/cognitive-v0.60-learned-trusted-staging",
    component_version="0.60.0",
)
assert builder.verify(request).ok
assert request["learned_preflight_provenance_fingerprint"]=="c"*64
assert request["learned_stage_readiness_checked"] is True
assert request["snapshot_fingerprint"]=="a"*64
assert request["execution_authority"] is False
assert request["push_authority"] is False
assert request["merge_authority"] is False
assert request["promotion_authority"] is False
assert "snapshot_fingerprint" not in decision.to_dict()
assert request["snapshot_fingerprint"]==evidence["snapshot_fingerprint"]

for field,value,reason in [
    ("evidence_fingerprint","0"*64,"learned_evidence_fingerprint_mismatch"),
    ("learned_preflight_provenance_fingerprint","1"*64,"learned_preflight_provenance_fingerprint_mismatch"),
    ("baseline_commit","other","learned_baseline_commit_mismatch"),
]:
    d=decision.to_dict(); d[field]=value
    try:
        builder.build(d,evidence,target_branch="agent/x",component_version="0.60.0")
        raise AssertionError(reason+" accepted")
    except LearnedTrustedStagingRequestError as exc:
        assert reason in str(exc)

d=decision.to_dict(); d["touched_files"]=["zoeos_integration/x.py"]
try:
    builder.build(d,evidence,target_branch="agent/x",component_version="0.60.0")
    raise AssertionError("file drift accepted")
except LearnedTrustedStagingRequestError as exc:
    assert "learned_touched_files_mismatch" in str(exc)

d=decision.to_dict(); d["required_tests"]=["compile"]
try:
    builder.build(d,evidence,target_branch="agent/x",component_version="0.60.0")
    raise AssertionError("test drift accepted")
except LearnedTrustedStagingRequestError as exc:
    assert "learned_required_tests_mismatch" in str(exc)

d=decision.to_dict(); d["ready_for_trusted_staging"]=False
try:
    builder.build(d,evidence,target_branch="agent/x",component_version="0.60.0")
    raise AssertionError("blocked readiness accepted")
except LearnedTrustedStagingRequestError as exc:
    assert "learned_stage_readiness_not_passed" in str(exc)

tampered=dict(request); tampered["learned_failure_key"]="evil"
assert "request_fingerprint_mismatch" in builder.verify(tampered).reasons

authority=dict(request); authority["merge_authority"]=True
authority.pop("request_fingerprint")
authority["request_fingerprint"]=hashlib.sha256(canonical(authority)).hexdigest()
assert "merge_authority_must_be_false" in builder.verify(authority).reasons

missing=dict(request); missing["learned_preflight_provenance_fingerprint"]=None
missing.pop("request_fingerprint")
missing["request_fingerprint"]=hashlib.sha256(canonical(missing)).hexdigest()
assert "learned_preflight_provenance_fingerprint_required" in builder.verify(missing).reasons

print(json.dumps({
    "v059_decision_adapted_without_invented_state":"pass",
    "sealed_evidence_snapshot_preserved":"pass",
    "learned_provenance_fingerprint_carried_forward":"pass",
    "evidence_fingerprint_drift_rejected":"pass",
    "provenance_fingerprint_drift_rejected":"pass",
    "baseline_drift_rejected":"pass",
    "file_scope_drift_rejected":"pass",
    "test_scope_drift_rejected":"pass",
    "blocked_readiness_rejected":"pass",
    "request_tamper_detected":"pass",
    "authority_escalation_rejected":"pass",
    "missing_lineage_rejected":"pass"
},indent=2))
