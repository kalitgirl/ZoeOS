from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class RepositoryVerificationStateGuardError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _h(v):
    return hashlib.sha256(v).hexdigest()

class RepositoryVerificationStateGuard:
    NONFINAL = {"missing", "pending", "queued", "in_progress"}
    TERMINAL_FAILURE = {"failure", "cancelled", "timed_out", "neutral", "skipped", "action_required", "stale"}

    def build(self, *, candidate_sha, status, conclusion="", validation_run=0, validation_number=0, status_count=0, component_version):
        r=[]
        sha=str(candidate_sha or "").strip(); status=str(status or "").strip(); conclusion=str(conclusion or "").strip()
        run=int(validation_run or 0); number=int(validation_number or 0); count=int(status_count or 0)
        if len(sha)!=40: r.append("candidate_sha_required")
        if status not in self.NONFINAL|{"completed"}: r.append("invalid_status")
        if status in self.NONFINAL and conclusion: r.append("nonfinal_status_must_not_have_conclusion")
        if status=="completed":
            if conclusion not in {"success"}|self.TERMINAL_FAILURE: r.append("invalid_conclusion")
            if run<=0: r.append("validation_run_required")
            if number<=0: r.append("validation_number_required")
        if count<0: r.append("status_count_must_not_be_negative")
        if not str(component_version or "").strip(): r.append("component_version_required")
        r=tuple(dict.fromkeys(r))
        if r: raise RepositoryVerificationStateGuardError("|".join(r))
        eligible=(status=="completed" and conclusion=="success")
        if eligible:
            classification="verified_stable"; next_action="eligible_as_stable_parent"
        elif status in self.NONFINAL:
            classification="unverified_pending"; next_action="hold_and_recheck_exact_sha"
        else:
            classification="verified_non_success"; next_action="quarantine_or_repair_candidate"
        decision={
            "schema_version":1,"component_version":str(component_version),"decision_kind":"repository_verification_state_guard",
            "candidate_sha":sha,"status":status,"conclusion":conclusion,"validation_run":run,"validation_number":number,
            "reported_status_count":count,"classification":classification,"eligible_as_stable_parent":eligible,
            "next_safe_action":next_action,"missing_or_pending_is_not_success":True,
            "completed_non_success_is_not_success":True,"exact_sha_success_required":True,
            "decision_advisory_only":True,"repository_action_performed":False,"promotion_performed":False,
        }
        decision["repository_verification_guard_fingerprint"]=_h(_c(decision))
        return decision

    @staticmethod
    def verify(d):
        d=dict(d or {}); r=[]
        fp=str(d.get("repository_verification_guard_fingerprint") or ""); m=dict(d); m.pop("repository_verification_guard_fingerprint", None)
        if d.get("schema_version")!=1: r.append("schema_version")
        if len(fp)!=64: r.append("repository_verification_guard_fingerprint_missing")
        elif _h(_c(m))!=fp: r.append("repository_verification_guard_fingerprint_mismatch")
        expected=(d.get("status")=="completed" and d.get("conclusion")=="success")
        if d.get("eligible_as_stable_parent") is not expected: r.append("stable_parent_false_claim")
        expected_class=("verified_stable" if expected else "unverified_pending" if d.get("status") in {"missing","pending","queued","in_progress"} else "verified_non_success")
        if d.get("classification")!=expected_class: r.append("classification_mismatch")
        for k in ("missing_or_pending_is_not_success","completed_non_success_is_not_success","exact_sha_success_required","decision_advisory_only"):
            if d.get(k) is not True: r.append(k+"_required")
        for k in ("repository_action_performed","promotion_performed"):
            if d.get(k) is not False: r.append(k+"_must_be_false")
        return Verification(not r, tuple(dict.fromkeys(r)))
