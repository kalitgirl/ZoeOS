import hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from zoeos_integration.repository_verification_state_guard import RepositoryVerificationStateGuard, RepositoryVerificationStateGuardError

def c(v): return json.dumps(v, sort_keys=True, separators=(",", ":")).encode()
SHA="827b846b6f35d2ddaa60501577efe04d9400c113"
g=RepositoryVerificationStateGuard()
pending=g.build(candidate_sha=SHA,status="pending",status_count=0,component_version="1.21.5.5.19.1")
assert g.verify(pending).ok and pending["eligible_as_stable_parent"] is False and pending["classification"]=="unverified_pending"
missing=g.build(candidate_sha=SHA,status="missing",component_version="1.21.5.5.19.1")
assert g.verify(missing).ok and missing["eligible_as_stable_parent"] is False
failed=g.build(candidate_sha=SHA,status="completed",conclusion="failure",validation_run=1,validation_number=203,status_count=1,component_version="1.21.5.5.19.1")
assert g.verify(failed).ok and failed["classification"]=="verified_non_success"
success=g.build(candidate_sha=SHA,status="completed",conclusion="success",validation_run=2,validation_number=203,status_count=1,component_version="1.21.5.5.19.1")
assert g.verify(success).ok and success["eligible_as_stable_parent"] is True
p2=g.build(candidate_sha=SHA,status="pending",status_count=0,component_version="1.21.5.5.19.1")
assert p2["repository_verification_guard_fingerprint"]==pending["repository_verification_guard_fingerprint"]
try:
    g.build(candidate_sha=SHA,status="pending",conclusion="success",component_version="1.21.5.5.19.1"); raise AssertionError
except RepositoryVerificationStateGuardError as e:
    assert "nonfinal_status_must_not_have_conclusion" in str(e)
changed=dict(pending); changed["eligible_as_stable_parent"]=True
assert "repository_verification_guard_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(pending); false["eligible_as_stable_parent"]=True; false.pop("repository_verification_guard_fingerprint"); false["repository_verification_guard_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "stable_parent_false_claim" in g.verify(false).reasons
promoted=dict(pending); promoted["promotion_performed"]=True; promoted.pop("repository_verification_guard_fingerprint"); promoted["repository_verification_guard_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in g.verify(promoted).reasons
print(json.dumps({
"pending_zero_status_candidate_is_not_stable":"pass","missing_candidate_is_not_stable":"pass","completed_failure_is_not_stable":"pass",
"completed_success_is_stable_eligible":"pass","decision_is_deterministic":"pass","nonfinal_success_claim_rejected":"pass",
"decision_tamper_detected":"pass","resealed_false_stability_claim_rejected":"pass","false_promotion_claim_rejected":"pass"}, indent=2))
