from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json

class FailedCandidateQuarantineError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class FailedCandidateQuarantine:
    """
    Seal a failed child-candidate validation result against the last verified
    stable parent.

    The quarantined child can never become the next stable baseline through
    this record. The record explicitly points orchestration back to the last
    verified parent while preserving the failed candidate as learning evidence.
    """

    @staticmethod
    def _validate_sha(value, label, reasons):
        text = str(value or "").strip()
        if len(text) != 40:
            reasons.append(label + "_required")
        return text

    def build(
        self,
        *,
        stable_parent_sha,
        stable_parent_validation_run,
        stable_parent_validation_number,
        candidate_sha,
        candidate_branch,
        candidate_validation_run,
        candidate_validation_number,
        workflow_name,
        failed_step,
        failure_conclusion,
        component_version,
    ):
        reasons = []

        stable_sha = self._validate_sha(
            stable_parent_sha, "stable_parent_sha", reasons
        )
        candidate = self._validate_sha(
            candidate_sha, "candidate_sha", reasons
        )

        stable_run = int(stable_parent_validation_run or 0)
        stable_number = int(stable_parent_validation_number or 0)
        failed_run = int(candidate_validation_run or 0)
        failed_number = int(candidate_validation_number or 0)

        if stable_run <= 0:
            reasons.append("stable_parent_validation_run_required")
        if stable_number <= 0:
            reasons.append("stable_parent_validation_number_required")
        if failed_run <= 0:
            reasons.append("candidate_validation_run_required")
        if failed_number <= 0:
            reasons.append("candidate_validation_number_required")

        branch = str(candidate_branch or "").strip()
        workflow = str(workflow_name or "").strip()
        step = str(failed_step or "").strip()
        conclusion = str(failure_conclusion or "").strip()

        if not branch:
            reasons.append("candidate_branch_required")
        if not workflow:
            reasons.append("workflow_name_required")
        if not step:
            reasons.append("failed_step_required")
        if conclusion != "failure":
            reasons.append("failure_conclusion_must_be_failure")
        if stable_sha == candidate and stable_sha:
            reasons.append("failed_candidate_must_differ_from_stable_parent")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise FailedCandidateQuarantineError("|".join(reasons))

        identity = {
            "stable_parent_sha": stable_sha,
            "candidate_sha": candidate,
            "candidate_validation_run": failed_run,
            "candidate_validation_number": failed_number,
            "workflow_name": workflow,
            "failed_step": step,
            "failure_conclusion": conclusion,
        }

        record = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "failed_candidate_quarantine",
            "stable_parent_sha": stable_sha,
            "stable_parent_validation_run": stable_run,
            "stable_parent_validation_number": stable_number,
            "candidate_sha": candidate,
            "candidate_branch": branch,
            "candidate_validation_run": failed_run,
            "candidate_validation_number": failed_number,
            "workflow_name": workflow,
            "failed_step": step,
            "failure_conclusion": conclusion,
            "candidate_is_stable": False,
            "candidate_is_quarantined": True,
            "next_safe_parent_sha": stable_sha,
            "next_safe_action": "start_from_last_verified_stable_parent",
            "next_safe_action_advisory_only": True,
            "failed_candidate_may_be_used_as_learning_evidence": True,
            "failed_candidate_may_be_used_as_parent": False,
            "dedupe_contract":
                "stable_parent_sha+candidate_sha+candidate_validation_run+failed_step",
            "dedupe_key": _sha256(_canonical(identity)),
            "execution_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
            "claims_candidate_promoted": False,
            "claims_candidate_stable": False,
        }
        record["quarantine_fingerprint"] = _sha256(_canonical(record))
        return record

    @staticmethod
    def verify(record):
        r = dict(record or {})
        reasons = []

        fp = str(r.get("quarantine_fingerprint") or "")
        material = dict(r)
        material.pop("quarantine_fingerprint", None)

        if r.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("quarantine_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("quarantine_fingerprint_mismatch")

        stable_sha = str(r.get("stable_parent_sha") or "")
        candidate_sha = str(r.get("candidate_sha") or "")
        if len(stable_sha) != 40:
            reasons.append("stable_parent_sha_required")
        if len(candidate_sha) != 40:
            reasons.append("candidate_sha_required")
        if stable_sha == candidate_sha and stable_sha:
            reasons.append("failed_candidate_must_differ_from_stable_parent")

        if r.get("failure_conclusion") != "failure":
            reasons.append("failure_conclusion_must_be_failure")
        if r.get("candidate_is_stable") is not False:
            reasons.append("candidate_is_stable_must_be_false")
        if r.get("candidate_is_quarantined") is not True:
            reasons.append("candidate_is_quarantined_must_be_true")
        if r.get("next_safe_parent_sha") != stable_sha:
            reasons.append("next_safe_parent_must_equal_stable_parent")
        if r.get("failed_candidate_may_be_used_as_parent") is not False:
            reasons.append("failed_candidate_parent_use_must_be_false")
        if r.get("failed_candidate_may_be_used_as_learning_evidence") is not True:
            reasons.append("failed_candidate_learning_use_must_be_true")
        if r.get("next_safe_action_advisory_only") is not True:
            reasons.append("next_safe_action_must_be_advisory")

        identity = {
            "stable_parent_sha": stable_sha,
            "candidate_sha": candidate_sha,
            "candidate_validation_run":
                int(r.get("candidate_validation_run") or 0),
            "candidate_validation_number":
                int(r.get("candidate_validation_number") or 0),
            "workflow_name": str(r.get("workflow_name") or ""),
            "failed_step": str(r.get("failed_step") or ""),
            "failure_conclusion":
                str(r.get("failure_conclusion") or ""),
        }
        if len(str(r.get("dedupe_key") or "")) != 64:
            reasons.append("dedupe_key_required")
        elif _sha256(_canonical(identity)) != r["dedupe_key"]:
            reasons.append("dedupe_key_mismatch")

        for key in (
            "execution_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
            "claims_candidate_promoted",
            "claims_candidate_stable",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(
            not reasons,
            tuple(dict.fromkeys(reasons)),
        )
