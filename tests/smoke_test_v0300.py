import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.change_evidence_bundle import ChangeEvidenceBundle, ChangeEvidenceError


tmp = Path(tempfile.mkdtemp())
builder = ChangeEvidenceBundle(tmp)

snapshot = {
    "schema_version": 1,
    "system_version": "0.30.0",
    "files": {"zoeos_integration/target.py": {"sha256": "a" * 64, "size": 12}},
    "missing": [],
    "fingerprint": "b" * 64,
}
plan = {
    "proposal_id": "prepare_target_fix",
    "title": "Prepare target fix",
    "snapshot_fingerprint": snapshot["fingerprint"],
    "touched_files": ["zoeos_integration/target.py"],
    "required_tests": ["smoke", "compile"],
}
plan_fp = builder.plan_fingerprint(plan)
preflight = {
    "snapshot": snapshot,
    "plan": plan,
    "report": {
        "ready_to_stage": True,
        "reasons": [],
        "snapshot_fingerprint": snapshot["fingerprint"],
        "plan_fingerprint": plan_fp,
    },
}

evidence = builder.build(
    preflight,
    baseline_commit="bbecb1862f741378c18ab1b01d18eb2852b505ee",
    system_version="0.30.0",
)

assert evidence["execution_authority"] is False
assert evidence["claims_executed"] is False
assert evidence["claims_promoted"] is False
assert len(evidence["evidence_fingerprint"]) == 64
assert evidence["touched_files"] == ["zoeos_integration/target.py"]
assert evidence["required_tests"] == ["compile", "smoke"]
assert builder.verify(evidence).ok

same = builder.build(
    preflight,
    baseline_commit="bbecb1862f741378c18ab1b01d18eb2852b505ee",
    system_version="0.30.0",
)
assert same == evidence

raw = json.dumps(evidence)
assert "TOP_SECRET_FILE_CONTENT" not in raw
assert "file_contents" not in raw

failed = json.loads(json.dumps(preflight))
failed["report"]["ready_to_stage"] = False
try:
    builder.build(failed, baseline_commit="abc", system_version="0.30.0")
    raise AssertionError("failed preflight accepted")
except ChangeEvidenceError as exc:
    assert "preflight_not_ready" in str(exc)

mutated = json.loads(json.dumps(preflight))
mutated["plan"]["title"] = "Mutated title"
try:
    builder.build(mutated, baseline_commit="abc", system_version="0.30.0")
    raise AssertionError("mutated plan accepted")
except ChangeEvidenceError as exc:
    assert "plan_fingerprint_mismatch" in str(exc)

escaped = json.loads(json.dumps(preflight))
escaped["plan"]["touched_files"] = ["../outside.py"]
escaped["report"]["plan_fingerprint"] = builder.plan_fingerprint(escaped["plan"])
try:
    builder.build(escaped, baseline_commit="abc", system_version="0.30.0")
    raise AssertionError("path escape accepted")
except ChangeEvidenceError as exc:
    assert str(exc) == "evidence_path_escape"

tampered = dict(evidence)
tampered["baseline_commit"] = "evil"
verification = builder.verify(tampered)
assert not verification.ok
assert "evidence_fingerprint_mismatch" in verification.reasons

false_claim = dict(evidence)
false_claim["claims_executed"] = True
material = dict(false_claim)
material.pop("evidence_fingerprint")
false_claim["evidence_fingerprint"] = hashlib.sha256(
    json.dumps(material, sort_keys=True, separators=(",", ":")).encode()
).hexdigest()
verification = builder.verify(false_claim)
assert not verification.ok
assert "claims_executed_must_be_false" in verification.reasons

path = tmp / "evidence" / "CHANGE_EVIDENCE.json"
builder.write(evidence, path)
loaded = json.loads(path.read_text())
assert loaded == evidence
assert builder.verify(loaded).ok
assert not path.with_suffix(".json.tmp").exists()

print(json.dumps({
    "successful_preflight_sealed": "pass",
    "deterministic_evidence": "pass",
    "content_not_persisted": "pass",
    "failed_preflight_rejected": "pass",
    "plan_mutation_rejected": "pass",
    "path_escape_rejected": "pass",
    "evidence_tamper_detected": "pass",
    "false_execution_claim_rejected": "pass",
    "atomic_write": "pass"
}, indent=2))
