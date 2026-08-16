import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.learned_promotion_review import LearnedPromotionReviewRecorder,LearnedPromotionReviewError

readiness={"ready_for_reviewed_promotion":True,"reasons":[],"request_fingerprint":"a"*64,"result_fingerprint":"b"*64,"learned_preflight_provenance_fingerprint":"c"*64,"learned_recipe_fingerprint":"d"*64,"merge_authority":False,"promotion_authority":False}
rec=LearnedPromotionReviewRecorder()
approved=rec.build(readiness,reviewer_id="trusted-reviewer",decision="approved",component_version="0.63.0")
assert rec.verify(approved).ok
assert approved["learned_recipe_fingerprint"]=="d"*64
blocked=dict(readiness); blocked["ready_for_reviewed_promotion"]=False; blocked["reasons"]=["validation_not_passed"]
try:
    rec.build(blocked,reviewer_id="trusted-reviewer",decision="approved",component_version="0.63.0")
    raise AssertionError("blocked approval accepted")
except LearnedPromotionReviewError:
    pass
rejected=rec.build(readiness,reviewer_id="trusted-reviewer",decision="rejected",reason_codes=["review_block"],component_version="0.63.0")
assert rec.verify(rejected).ok
assert "reviewer_id" not in json.dumps(rec.learning_event(rejected))
print("v0.63 smoke: PASS")
