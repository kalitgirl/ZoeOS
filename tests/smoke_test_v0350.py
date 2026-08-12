import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.promotion_review_record import SealedPromotionReview,PromotionReviewError

ready={
 "ready_for_reviewed_promotion":True,"reasons":[],
 "request_fingerprint":"a"*64,"result_fingerprint":"b"*64,
 "baseline_commit":"ef54a1fe77c0d1bda4648ec678bbe4a52e77643b",
 "target_branch":"feature/zoeos-cognitive-v0.35-promotion-review",
 "required_test_ids":["compile","smoke"],
 "merge_authority":False,"promotion_authority":False,
}
builder=SealedPromotionReview()

approved=builder.build(ready,reviewer_id="trusted-reviewer",decision="approved")
assert builder.verify(approved).ok
assert approved["review_decision"]=="approved"
assert approved["claims_promoted"] is False
assert approved["promotion_authority"] is False
assert builder.build(ready,reviewer_id="trusted-reviewer",decision="approved")==approved

blocked=dict(ready); blocked["ready_for_reviewed_promotion"]=False; blocked["reasons"]=["validation_not_passed"]
try:
    builder.build(blocked,reviewer_id="trusted-reviewer",decision="approved")
    raise AssertionError("blocked readiness approved")
except PromotionReviewError as exc:
    assert "cannot_approve_blocked_readiness" in str(exc)

rejected=builder.build(ready,reviewer_id="trusted-reviewer",decision="rejected",reason_codes=["manual_review_scope_concern"])
assert builder.verify(rejected).ok
event=builder.learning_event(rejected)
assert event["outcome"]=="rejected"
assert event["failed_checks"]==["manual_review_scope_concern"]
assert event["advisory_only"] is True

try:
    builder.build(ready,reviewer_id="trusted-reviewer",decision="rejected")
    raise AssertionError("reasonless rejection accepted")
except PromotionReviewError as exc:
    assert "rejection_reason_required" in str(exc)

tampered=dict(approved); tampered["reviewer_id"]="fake"
v=builder.verify(tampered)
assert not v.ok and "review_fingerprint_mismatch" in v.reasons

false_claim=dict(approved); false_claim["claims_promoted"]=True
m=dict(false_claim); m.pop("review_fingerprint")
false_claim["review_fingerprint"]=hashlib.sha256(json.dumps(m,sort_keys=True,separators=(",",":")).encode()).hexdigest()
v=builder.verify(false_claim)
assert not v.ok and "claims_promoted_must_be_false" in v.reasons

authority=dict(approved); authority["merge_authority"]=True
m=dict(authority); m.pop("review_fingerprint")
authority["review_fingerprint"]=hashlib.sha256(json.dumps(m,sort_keys=True,separators=(",",":")).encode()).hexdigest()
v=builder.verify(authority)
assert not v.ok and "merge_authority_must_be_false" in v.reasons

for kwargs,reason in [
    ({"reviewer_id":"","decision":"approved"},"reviewer_id_required"),
    ({"reviewer_id":"r","decision":"maybe"},"invalid_review_decision"),
]:
    try:
        builder.build(ready,**kwargs)
        raise AssertionError("invalid review accepted")
    except PromotionReviewError as exc:
        assert reason in str(exc)

tmp=Path(tempfile.mkdtemp()); p=tmp/"reviews"/"PROMOTION_REVIEW.json"
builder.write(approved,p)
assert json.loads(p.read_text())==approved
assert not p.with_suffix(".json.tmp").exists()

print(json.dumps({
 "ready_candidate_can_be_approved":"pass",
 "deterministic_review_record":"pass",
 "blocked_candidate_cannot_be_approved":"pass",
 "reasoned_rejection_supported":"pass",
 "reasonless_rejection_rejected":"pass",
 "review_tamper_detected":"pass",
 "false_promotion_claim_rejected":"pass",
 "authority_escalation_rejected":"pass",
 "invalid_reviewer_or_decision_rejected":"pass",
 "privacy_minimised_learning_event":"pass",
 "atomic_write":"pass"
},indent=2))
