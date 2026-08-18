from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib
import json

class PostPushVerificationGateError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class PostPushVerificationGate:
    @staticmethod
    def _verify_push_receipt(r):
        r = dict(r or {})
        reasons = []
        fp = str(r.get("push_execution_fingerprint") or "")
        material = dict(r)
        material.pop("push_execution_fingerprint", None)
        if r.get("schema_version") != 1:
            reasons.append("push_receipt_schema_version")
        if len(fp) != 64:
            reasons.append("push_execution_fingerprint_missing")
        elif _sha(_canonical(material)) != fp:
            reasons.append("push_execution_fingerprint_mismatch")
        if len(str(r.get("validated_commit_sha") or "")) != 40:
            reasons.append("validated_commit_sha_required")
        if r.get("remote_name") != "origin":
            reasons.append("remote_name_must_be_origin")
        if r.get("remote_head_after_push") != r.get("validated_commit_sha"):
            reasons.append("remote_head_after_push_mismatch")
        for key in (
            "local_head_reverified", "local_branch_reverified",
            "remote_head_reverified_before_push", "non_force_ancestry_check_passed",
            "exact_validated_sha_pushed", "remote_head_verified_after_push", "push_performed",
        ):
            if r.get(key) is not True:
                reasons.append(key + "_required")
        for key in (
            "force_push_performed", "merge_performed", "promotion_performed", "release_performed",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def build(self, push_receipt, repository_validation, *, observed_remote_sha, component_version):
        receipt = dict(push_receipt or {})
        evidence = dict(repository_validation or {})
        reasons = list(self._verify_push_receipt(receipt))
        pushed_sha = str(receipt.get("validated_commit_sha") or "")
        observed_sha = str(observed_remote_sha or "").strip()
        candidate_sha = str(evidence.get("candidate_sha") or "").strip()
        status = str(evidence.get("status") or "").strip()
        conclusion = str(evidence.get("conclusion") or "").strip()
        run = int(evidence.get("validation_run") or 0)
        number = int(evidence.get("validation_number") or 0)
        if observed_sha != pushed_sha:
            reasons.append("observed_remote_sha_mismatch")
        if candidate_sha != pushed_sha:
            reasons.append("validation_candidate_sha_mismatch")
        if status != "completed":
            reasons.append("validation_status_must_be_completed")
        if conclusion != "success":
            reasons.append("validation_conclusion_must_be_success")
        if run <= 0:
            reasons.append("validation_run_required")
        if number <= 0:
            reasons.append("validation_number_required")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")
        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise PostPushVerificationGateError("|".join(reasons))
        decision = {
            "schema_version": 1,
            "component_version": str(component_version),
            "decision_kind": "post_push_verification_gate",
            "push_execution_fingerprint": receipt["push_execution_fingerprint"],
            "remote_name": receipt["remote_name"],
            "target_branch": receipt["target_branch"],
            "pushed_commit_sha": pushed_sha,
            "observed_remote_sha": observed_sha,
            "validation_candidate_sha": candidate_sha,
            "validation_status": status,
            "validation_conclusion": conclusion,
            "validation_run": run,
            "validation_number": number,
            "remote_still_matches_pushed_sha": True,
            "repository_validation_matches_pushed_sha": True,
            "repository_validation_completed_success": True,
            "merge_preparation_permitted_next": True,
            "stable_promotion_permitted_next": False,
            "decision_advisory_only": True,
            "merge_performed": False,
            "promotion_performed": False,
            "release_performed": False,
            "push_performed": False,
        }
        decision["post_push_verification_fingerprint"] = _sha(_canonical(decision))
        return decision

    @staticmethod
    def verify(decision):
        d = dict(decision or {})
        reasons = []
        fp = str(d.get("post_push_verification_fingerprint") or "")
        material = dict(d)
        material.pop("post_push_verification_fingerprint", None)
        if d.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("post_push_verification_fingerprint_missing")
        elif _sha(_canonical(material)) != fp:
            reasons.append("post_push_verification_fingerprint_mismatch")
        if d.get("observed_remote_sha") != d.get("pushed_commit_sha"):
            reasons.append("remote_sha_must_equal_pushed_commit")
        if d.get("validation_candidate_sha") != d.get("pushed_commit_sha"):
            reasons.append("validation_sha_must_equal_pushed_commit")
        if d.get("validation_status") != "completed":
            reasons.append("validation_status_must_be_completed")
        if d.get("validation_conclusion") != "success":
            reasons.append("validation_conclusion_must_be_success")
        for key in (
            "remote_still_matches_pushed_sha", "repository_validation_matches_pushed_sha",
            "repository_validation_completed_success", "merge_preparation_permitted_next",
            "decision_advisory_only",
        ):
            if d.get(key) is not True:
                reasons.append(key + "_required")
        if d.get("stable_promotion_permitted_next") is not False:
            reasons.append("stable_promotion_must_remain_blocked")
        for key in ("merge_performed", "promotion_performed", "release_performed", "push_performed"):
            if d.get(key) is not False:
                reasons.append(key + "_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
