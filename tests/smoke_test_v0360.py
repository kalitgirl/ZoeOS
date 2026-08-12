import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.promotion_packet import (
    SealedPromotionPacket,
    PromotionPacketError,
)

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()

baseline = "6adda25a417b1b36c308ff7b08f43fe7f067400c"

review = {
    "schema_version": 1,
    "component_version": "0.35.0",
    "reviewer_id": "trusted-reviewer",
    "review_decision": "approved",
    "reason_codes": [],
    "ready_for_reviewed_promotion": True,
    "readiness_reasons": [],
    "request_fingerprint": "a" * 64,
    "result_fingerprint": "b" * 64,
    "baseline_commit": baseline,
    "target_branch": "feature/zoeos-cognitive-v0.36-promotion-packet",
    "required_test_ids": ["compile", "smoke"],
    "claims_pushed": False,
    "claims_merged": False,
    "claims_promoted": False,
    "push_authority": False,
    "merge_authority": False,
    "promotion_authority": False,
}
review["review_fingerprint"] = hashlib.sha256(canonical(review)).hexdigest()

builder = SealedPromotionPacket()

packet = builder.build(
    review,
    current_baseline_commit=baseline,
    target_version="0.36.0",
)
assert builder.verify(packet).ok
assert packet["target_version"] == "0.36.0"
assert packet["promotion_authority"] is False
assert packet["claims_promoted"] is False
assert len(packet["packet_fingerprint"]) == 64

same = builder.build(
    review,
    current_baseline_commit=baseline,
    target_version="0.36.0",
)
assert same == packet

rejected = json.loads(json.dumps(review))
rejected["review_decision"] = "rejected"
rejected["reason_codes"] = ["manual_scope_concern"]
material = dict(rejected)
material.pop("review_fingerprint")
rejected["review_fingerprint"] = hashlib.sha256(canonical(material)).hexdigest()
try:
    builder.build(
        rejected,
        current_baseline_commit=baseline,
        target_version="0.36.0",
    )
    raise AssertionError("rejected review accepted")
except PromotionPacketError as exc:
    assert "approved_review_required" in str(exc)

try:
    builder.build(
        review,
        current_baseline_commit="newer-baseline",
        target_version="0.36.0",
    )
    raise AssertionError("stale baseline accepted")
except PromotionPacketError as exc:
    assert "baseline_commit_mismatch" in str(exc)

tampered_review = dict(review)
tampered_review["reviewer_id"] = "fake"
try:
    builder.build(
        tampered_review,
        current_baseline_commit=baseline,
        target_version="0.36.0",
    )
    raise AssertionError("tampered review accepted")
except PromotionPacketError as exc:
    assert "review_fingerprint_mismatch" in str(exc)

try:
    builder.build(
        review,
        current_baseline_commit=baseline,
        target_version="latest",
    )
    raise AssertionError("invalid version accepted")
except PromotionPacketError as exc:
    assert str(exc) == "invalid_target_version"

bad_branch = json.loads(json.dumps(review))
bad_branch["target_branch"] = "../"
material = dict(bad_branch)
material.pop("review_fingerprint")
bad_branch["review_fingerprint"] = hashlib.sha256(canonical(material)).hexdigest()
try:
    builder.build(
        bad_branch,
        current_baseline_commit=baseline,
        target_version="0.36.0",
    )
    raise AssertionError("invalid branch accepted")
except PromotionPacketError as exc:
    assert str(exc) == "invalid_target_branch"

tampered_packet = dict(packet)
tampered_packet["target_version"] = "9.9.9"
verification = builder.verify(tampered_packet)
assert not verification.ok
assert "packet_fingerprint_mismatch" in verification.reasons

authority = dict(packet)
authority["promotion_authority"] = True
material = dict(authority)
material.pop("packet_fingerprint")
authority["packet_fingerprint"] = hashlib.sha256(canonical(material)).hexdigest()
verification = builder.verify(authority)
assert not verification.ok
assert "promotion_authority_must_be_false" in verification.reasons

false_claim = dict(packet)
false_claim["claims_promoted"] = True
material = dict(false_claim)
material.pop("packet_fingerprint")
false_claim["packet_fingerprint"] = hashlib.sha256(canonical(material)).hexdigest()
verification = builder.verify(false_claim)
assert not verification.ok
assert "claims_promoted_must_be_false" in verification.reasons

event = builder.learning_event_from_error(
    "baseline_commit_mismatch|review_fingerprint_mismatch"
)
assert event["failed_checks"] == [
    "baseline_commit_mismatch",
    "review_fingerprint_mismatch",
]
assert event["advisory_only"] is True

tmp = Path(tempfile.mkdtemp())
path = tmp / "promotion" / "PACKET.json"
builder.write(packet, path)
assert json.loads(path.read_text()) == packet
assert not path.with_suffix(".json.tmp").exists()

print(json.dumps({
    "approved_review_builds_packet": "pass",
    "deterministic_packet": "pass",
    "rejected_review_blocked": "pass",
    "stale_baseline_blocked": "pass",
    "tampered_review_blocked": "pass",
    "invalid_version_rejected": "pass",
    "invalid_branch_rejected": "pass",
    "packet_tamper_detected": "pass",
    "authority_escalation_rejected": "pass",
    "false_promotion_claim_rejected": "pass",
    "privacy_minimised_blocker_learning": "pass",
    "atomic_write": "pass"
}, indent=2))
