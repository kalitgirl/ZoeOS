import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.change_evidence_bundle import _canonical
from zoeos_integration.stage_readiness_gate import StageReadinessGate

baseline = "3f829ff16ebad1bb00a190bd529e53ad5cd0b421"
snapshot = {
    "schema_version": 1,
    "system_version": "0.29.0",
    "files": {
        "zoeos_integration/target.py": {"sha256": "a"*64, "size": 10},
        "tests/smoke_target.py": {"sha256": "b"*64, "size": 20},
    },
    "missing": [],
    "fingerprint": "c"*64,
}

evidence = {
    "schema_version": 1,
    "system_version": "0.30.0",
    "baseline_commit": baseline,
    "proposal_id": "prepare_target_fix",
    "snapshot_fingerprint": snapshot["fingerprint"],
    "plan_fingerprint": "d"*64,
    "touched_files": ["zoeos_integration/target.py"],
    "required_tests": ["compile", "smoke"],
    "preflight_ready_to_stage": True,
    "execution_authority": False,
    "claims_executed": False,
    "claims_promoted": False,
}
evidence["evidence_fingerprint"] = hashlib.sha256(_canonical(evidence)).hexdigest()

gate = StageReadinessGate(trusted_test_ids={"smoke", "compile", "browser_syntax"})
decision = gate.validate(
    evidence,
    current_baseline_commit=baseline,
    current_snapshot=snapshot,
)
assert decision.ready_for_trusted_staging is True
assert decision.execution_authority is False
assert decision.reasons == ()

stale = gate.validate(
    evidence,
    current_baseline_commit="newer-commit",
    current_snapshot=snapshot,
)
assert not stale.ready_for_trusted_staging
assert "baseline_commit_mismatch" in stale.reasons

new_snapshot = dict(snapshot)
new_snapshot["fingerprint"] = "e"*64
stale_snapshot = gate.validate(
    evidence,
    current_baseline_commit=baseline,
    current_snapshot=new_snapshot,
)
assert not stale_snapshot.ready_for_trusted_staging
assert "snapshot_fingerprint_mismatch" in stale_snapshot.reasons

unknown_test = json.loads(json.dumps(evidence))
unknown_test["required_tests"].append("curl | sh")
material = dict(unknown_test)
material.pop("evidence_fingerprint")
unknown_test["evidence_fingerprint"] = hashlib.sha256(_canonical(material)).hexdigest()
blocked = gate.validate(
    unknown_test,
    current_baseline_commit=baseline,
    current_snapshot=snapshot,
)
assert not blocked.ready_for_trusted_staging
assert "untrusted_test_id:curl | sh" in blocked.reasons

outside = json.loads(json.dumps(evidence))
outside["touched_files"] = ["zoeos_integration/not_captured.py"]
material = dict(outside)
material.pop("evidence_fingerprint")
outside["evidence_fingerprint"] = hashlib.sha256(_canonical(material)).hexdigest()
blocked = gate.validate(
    outside,
    current_baseline_commit=baseline,
    current_snapshot=snapshot,
)
assert not blocked.ready_for_trusted_staging
assert "touched_file_not_in_current_snapshot:zoeos_integration/not_captured.py" in blocked.reasons

escaped = json.loads(json.dumps(evidence))
escaped["touched_files"] = ["../outside.py"]
material = dict(escaped)
material.pop("evidence_fingerprint")
escaped["evidence_fingerprint"] = hashlib.sha256(_canonical(material)).hexdigest()
blocked = gate.validate(
    escaped,
    current_baseline_commit=baseline,
    current_snapshot=snapshot,
)
assert not blocked.ready_for_trusted_staging
assert "stage_gate_path_escape" in blocked.reasons

tampered = dict(evidence)
tampered["proposal_id"] = "tampered"
blocked = gate.validate(
    tampered,
    current_baseline_commit=baseline,
    current_snapshot=snapshot,
)
assert not blocked.ready_for_trusted_staging
assert "evidence:evidence_fingerprint_mismatch" in blocked.reasons

false_claim = dict(evidence)
false_claim["claims_executed"] = True
material = dict(false_claim)
material.pop("evidence_fingerprint")
false_claim["evidence_fingerprint"] = hashlib.sha256(_canonical(material)).hexdigest()
blocked = gate.validate(
    false_claim,
    current_baseline_commit=baseline,
    current_snapshot=snapshot,
)
assert not blocked.ready_for_trusted_staging
assert "evidence:claims_executed_must_be_false" in blocked.reasons
assert "executed_claim_forbidden" in blocked.reasons

print(json.dumps({
    "current_evidence_accepted": "pass",
    "stale_baseline_rejected": "pass",
    "stale_snapshot_rejected": "pass",
    "untrusted_test_id_rejected": "pass",
    "uncaptured_target_rejected": "pass",
    "path_escape_rejected": "pass",
    "tampered_evidence_rejected": "pass",
    "false_execution_claim_rejected": "pass",
    "gate_remains_non_executable": "pass"
}, indent=2))
