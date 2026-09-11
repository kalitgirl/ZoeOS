import hashlib
import json

from zoeos_integration.self_build_handoff_freshness import (
    SelfBuildHandoffFreshnessError,
    verify_self_build_handoff_freshness,
)

BASELINE = "39a4fde0b245fe436887eb13142f8997dabbd7e0"
OTHER = "06eae1f853b625b69aae79dcbcf72e7202911ee6"
SAFE_AUTHORITY = {
    "mode": "advisory_only",
    "may_execute_commands": False,
    "may_edit_files": False,
    "may_stage_or_push": False,
    "may_merge": False,
    "may_promote": False,
}


def fingerprint(payload):
    material = dict(payload)
    material.pop("fingerprint_sha256", None)
    canonical = json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def make_seal(**overrides):
    seal = {
        "schema": "zoeos.self-build-handoff-seal.v1",
        "baseline_commit_sha": BASELINE,
        "readiness_schema": "zoeos.self-build-readiness.v1",
        "verification_schema": "zoeos.self-build-readiness-verification.v1",
        "readiness_fingerprint_sha256": "1" * 64,
        "verification_fingerprint_sha256": "2" * 64,
        "sealed_for": "self_change_preflight",
        "ready_for_self_change_preflight": True,
        "blockers": [],
        "authority": dict(SAFE_AUTHORITY),
    }
    seal.update(overrides)
    seal["fingerprint_sha256"] = fingerprint(seal)
    return seal


seal = make_seal()
a = verify_self_build_handoff_freshness(seal, current_commit_sha=BASELINE)
b = verify_self_build_handoff_freshness(seal, current_commit_sha=BASELINE)
assert a == b
assert a["fresh_for_self_change_preflight"] is True
assert a["blockers"] == []
assert len(a["fingerprint_sha256"]) == 64

bound = verify_self_build_handoff_freshness(
    seal,
    current_commit_sha=BASELINE,
    expected_handoff_fingerprint_sha256=seal["fingerprint_sha256"],
)
assert bound["fresh_for_self_change_preflight"] is True

advanced = verify_self_build_handoff_freshness(seal, current_commit_sha=OTHER)
assert advanced["fresh_for_self_change_preflight"] is False
assert "project_state_advanced_after_handoff_seal" in advanced["blockers"]

blocked = verify_self_build_handoff_freshness(make_seal(blockers=["existing_blocker"]), current_commit_sha=BASELINE)
assert blocked["fresh_for_self_change_preflight"] is False
assert "handoff_seal_has_blockers" in blocked["blockers"]

escalated_authority = dict(SAFE_AUTHORITY)
escalated_authority["may_edit_files"] = True
escalated = verify_self_build_handoff_freshness(make_seal(authority=escalated_authority), current_commit_sha=BASELINE)
assert escalated["fresh_for_self_change_preflight"] is False
assert "handoff_seal_authority_escalation" in escalated["blockers"]

tampered = make_seal()
tampered["sealed_for"] = "something_else"
try:
    verify_self_build_handoff_freshness(tampered, current_commit_sha=BASELINE)
    raise AssertionError("tampered seal must fail integrity validation")
except SelfBuildHandoffFreshnessError as exc:
    assert "fingerprint_mismatch" in str(exc)

try:
    verify_self_build_handoff_freshness(seal, current_commit_sha="not-a-commit")
    raise AssertionError("malformed current commit must be rejected")
except SelfBuildHandoffFreshnessError as exc:
    assert "40_hex" in str(exc)

try:
    verify_self_build_handoff_freshness(
        seal,
        current_commit_sha=BASELINE,
        expected_handoff_fingerprint_sha256="f" * 64,
    )
    raise AssertionError("unexpected handoff fingerprint must be rejected")
except SelfBuildHandoffFreshnessError as exc:
    assert "unexpected_handoff_seal_fingerprint" in str(exc)

assert a["authority"] == SAFE_AUTHORITY
assert not any(a["authority"].values()) is False or a["authority"]["mode"] == "advisory_only"
assert a["authority"]["may_execute_commands"] is False
assert a["authority"]["may_edit_files"] is False
assert a["authority"]["may_stage_or_push"] is False
assert a["authority"]["may_merge"] is False
assert a["authority"]["may_promote"] is False

print(json.dumps({
    "v0144_handoff_freshness_deterministic": "pass",
    "v0144_current_commit_binding": "pass",
    "v0144_post_seal_project_drift_blocks_preflight": "pass",
    "v0144_expected_seal_fingerprint_binding": "pass",
    "v0144_tampered_seal_rejected": "pass",
    "v0144_blocked_seal_stays_blocked": "pass",
    "v0144_authority_escalation_blocks_preflight": "pass",
    "v0144_freshness_gate_has_no_execution_authority": "pass"
}, indent=2))
