import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.promotion_history_advisor import PromotionHistoryAdvisor,PromotionHistoryIntegrityError

path=Path(tempfile.mkdtemp())/"PROMOTION_HISTORY.jsonl"
advisor=PromotionHistoryAdvisor(path)
def event(outcome,failed=()):
    return {"event_type":"trusted_promotion_outcome","outcome":outcome,"failed_checks":list(failed),"advisory_only":True}

advisor.append_verified_event(event("succeeded"))
advisor.append_verified_event(event("failed",["promotion_release_not_observed"]))
advisor.append_verified_event(event("failed",["promotion_release_not_observed"]))
verification=advisor.verify_integrity()
assert verification.ok and verification.record_count==3

proposals=advisor.recommend()
assert len(proposals)==1
proposal=proposals[0]
assert proposal["proposal_id"]=="harden_promotion_promotion_release_not_observed"
assert proposal["source"]=="verified_promotion_history"
assert proposal["executable"] is False and proposal["advisory_only"] is True

raw=path.read_text()
assert "promoter_id" not in raw
assert "artifact_name" not in raw
assert "TOP_SECRET_PROJECT_CONTENT" not in raw

try:
    advisor.append_verified_event(event("succeeded",["fake_blocker"]))
    raise AssertionError("success smuggled blocker")
except ValueError as exc:
    assert str(exc)=="successful_outcome_cannot_have_failed_checks"

wrong=event("failed",["x"]);wrong["event_type"]="shell_command_result"
try:
    advisor.append_verified_event(wrong)
    raise AssertionError("unsupported event accepted")
except ValueError as exc:
    assert str(exc)=="unsupported_event_type"

lines=path.read_text().splitlines()
first=json.loads(lines[0]);first["outcome"]="failed"
lines[0]=json.dumps(first,sort_keys=True)
path.write_text("\n".join(lines)+"\n")
corrupt=PromotionHistoryAdvisor(path)
check=corrupt.verify_integrity()
assert not check.ok and check.reason=="record_hash_mismatch"
for action in (corrupt.read,corrupt.recommend):
    try:
        action()
        raise AssertionError("corrupt history used")
    except PromotionHistoryIntegrityError:
        pass

print(json.dumps({
 "hash_chained_history":"pass",
 "recurring_blocker_recommendation":"pass",
 "recommendation_non_executable":"pass",
 "privacy_minimised_storage":"pass",
 "successful_outcome_cannot_smuggle_blocker":"pass",
 "unsupported_event_rejected":"pass",
 "tamper_detection":"pass",
 "corrupt_history_fails_closed":"pass"
},indent=2))
