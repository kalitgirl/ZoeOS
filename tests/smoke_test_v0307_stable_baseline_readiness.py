import hashlib
import json
import tempfile
from pathlib import Path

from zoeos_integration.self_build_readiness import build_self_build_readiness
from zoeos_integration.self_build_readiness_verifier import verify_self_build_readiness

BASELINE = "d" * 40


def write_stable(root: Path, version: str) -> None:
    release = root / "releases" / f"v{version}"
    release.mkdir(parents=True, exist_ok=True)
    artifact = release / f"ZoeOS_v{version}_stable_step.json"
    artifact.write_text(
        json.dumps({"schema": "zoeos.stable-step.v1", "version": version}) + "\n",
        encoding="utf-8",
    )
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    (release / "SHA256SUMS.txt").write_text(
        f"{digest}  {artifact.name}\n",
        encoding="utf-8",
    )


def make_fixture() -> Path:
    root = Path(tempfile.mkdtemp())
    write_stable(root, "1.0.0")
    (root / "SELF_INSPECTION_MANIFEST.json").write_text(
        json.dumps({
            "inspect_before_change": ["STABLE_BASELINE_MANIFEST.json"],
            "required_validation": ["smoke"],
        }),
        encoding="utf-8",
    )
    (root / "STABLE_BASELINE_MANIFEST.json").write_text("{}\n", encoding="utf-8")
    return root


clean = make_fixture()
first = build_self_build_readiness(clean, system_version="0.30.7", baseline_commit_sha=BASELINE)
second = build_self_build_readiness(clean, system_version="0.30.7", baseline_commit_sha=BASELINE)
assert first == second
assert first["ready_for_self_change_preflight"] is True
assert first["blockers"] == []
stable = first["stable_baseline_evidence"]
assert stable["latest_stable_version"] == "1.0.0"
assert stable["current_repository_commit_sha"] == BASELINE
assert stable["repository_head_is_separate_from_stable_release_identity"] is True
assert len(stable["fingerprint_sha256"]) == 64

verified = verify_self_build_readiness(clean, first, expected_baseline_commit_sha=BASELINE)
assert verified["ready_for_self_change_preflight_handoff"] is True
assert verified["stable_baseline_evidence_current"] is True
assert verified["current_stable_baseline_fingerprint_sha256"] == stable["fingerprint_sha256"]

# Introduce a newer stable-shaped but incomplete release after readiness was built.
# It is intentionally outside the control snapshot so the dedicated baseline
# revalidation must catch the change rather than relying on snapshot drift.
newer = clean / "releases/v1.1.0"
newer.mkdir(parents=True)
(newer / "ZoeOS_v1.1.0_stable_step.json").write_text(
    json.dumps({"schema": "zoeos.stable-step.v1", "version": "1.1.0"}),
    encoding="utf-8",
)
post_drift = verify_self_build_readiness(clean, first, expected_baseline_commit_sha=BASELINE)
assert post_drift["ready_for_self_change_preflight_handoff"] is False
assert post_drift["stable_baseline_evidence_current"] is False
assert any(
    item.startswith("stable_baseline:newer_stable_candidate_invalid:1.1.0:")
    for item in post_drift["blockers"]
)

malformed = build_self_build_readiness(clean, system_version="0.30.7", baseline_commit_sha=BASELINE)
assert malformed["ready_for_self_change_preflight"] is False
assert malformed["stable_baseline_evidence"] is None
assert any(
    item.startswith("stable_baseline:newer_stable_candidate_invalid:1.1.0:")
    for item in malformed["blockers"]
)

legacy = Path(tempfile.mkdtemp())
(legacy / "SELF_INSPECTION_MANIFEST.json").write_text(
    json.dumps({"inspect_before_change": ["CONTROL.json"]}), encoding="utf-8"
)
(legacy / "CONTROL.json").write_text("{}\n", encoding="utf-8")
legacy_packet = build_self_build_readiness(
    legacy,
    system_version="0.14.1",
    baseline_commit_sha=BASELINE,
)
assert legacy_packet["ready_for_self_change_preflight"] is True
assert legacy_packet["stable_baseline_evidence"] is None
legacy_verified = verify_self_build_readiness(
    legacy,
    legacy_packet,
    expected_baseline_commit_sha=BASELINE,
)
assert legacy_verified["ready_for_self_change_preflight_handoff"] is True
assert legacy_verified["stable_baseline_evidence_current"] is True

assert first["authority"] == {
    "mode": "advisory_only",
    "may_execute_commands": False,
    "may_edit_files": False,
    "may_stage_or_push": False,
    "may_merge": False,
    "may_promote": False,
}
assert verified["authority"] == first["authority"]

print(json.dumps({
    "v0307_readiness_binds_stable_baseline": "pass",
    "v0307_newer_malformed_stable_blocks_readiness": "pass",
    "v0307_verifier_revalidates_stable_baseline": "pass",
    "v0307_post_readiness_release_drift_blocks_handoff": "pass",
    "v0307_legacy_readiness_without_stable_control_preserved": "pass",
    "v0307_stable_baseline_binding_deterministic": "pass",
    "v0307_stable_baseline_binding_has_no_execution_authority": "pass"
}, indent=2))
