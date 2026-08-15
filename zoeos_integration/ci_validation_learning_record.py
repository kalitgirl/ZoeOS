from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json

class CIValidationLearningRecordError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class CIValidationLearningRecord:
    ALLOWED_STATUS = {"completed"}
    ALLOWED_CONCLUSIONS = {"success", "failure", "cancelled", "timed_out", "action_required", "neutral", "skipped", "stale"}

    def build(self, observation, *, component_version):
        o = dict(observation or {})
        reasons = []
        run_id = int(o.get("run_id") or 0)
        run_number = int(o.get("run_number") or 0)
        workflow_name = str(o.get("workflow_name") or "").strip()
        status = str(o.get("status") or "").strip()
        conclusion = str(o.get("conclusion") or "").strip()
        head_sha = str(o.get("head_sha") or "").strip()
        head_branch = str(o.get("head_branch") or "").strip()
        failed_step = str(o.get("failed_step") or "").strip()
        annotation = str(o.get("failure_annotation") or "").strip()
        if run_id <= 0: reasons.append("run_id_required")
        if run_number <= 0: reasons.append("run_number_required")
        if not workflow_name: reasons.append("workflow_name_required")
        if status not in self.ALLOWED_STATUS: reasons.append("status_must_be_completed")
        if conclusion not in self.ALLOWED_CONCLUSIONS: reasons.append("invalid_conclusion")
        if len(head_sha) != 40: reasons.append("head_sha_required")
        if not head_branch: reasons.append("head_branch_required")
        if conclusion == "failure" and not failed_step: reasons.append("failed_step_required_for_failure")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        for key in ("commands_executed_by_component", "files_modified_by_component", "github_writes_performed_by_component"):
            if o.get(key) is not False: reasons.append(key + "_must_be_false")
        reasons = tuple(dict.fromkeys(reasons))
        if reasons: raise CIValidationLearningRecordError("|".join(reasons))
        outcome = "ci_validation_success" if conclusion == "success" else "ci_validation_failure"
        identity = {"run_id": run_id, "run_number": run_number, "head_sha": head_sha, "workflow_name": workflow_name, "conclusion": conclusion, "failed_step": failed_step}
        dedupe_key = _sha256(_canonical(identity))
        record = {
            "schema_version": 1,
            "component_version": str(component_version),
            "source": "caller_supplied_github_actions_observation",
            "workflow_name": workflow_name,
            "run_id": run_id,
            "run_number": run_number,
            "status": status,
            "conclusion": conclusion,
            "head_sha": head_sha,
            "head_branch": head_branch,
            "failed_step": failed_step,
            "failure_annotation": annotation,
            "outcome": outcome,
            "lesson_key": "ci_failure:" + failed_step if conclusion != "success" else "ci_validation_passed",
            "dedupe_contract": "run_id+run_number+head_sha+workflow_name+conclusion+failed_step",
            "dedupe_key": dedupe_key,
            "recommended_next_safe_action": "inspect_failed_validation_before_next_change" if conclusion != "success" else "consider_reviewed_next_step",
            "recommended_next_safe_action_advisory_only": True,
            "commands_executed_by_component": False,
            "files_modified_by_component": False,
            "github_writes_performed_by_component": False,
            "execution_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        record["learning_record_fingerprint"] = _sha256(_canonical(record))
        return record

    @staticmethod
    def verify(record):
        r = dict(record or {})
        reasons = []
        expected = str(r.get("learning_record_fingerprint") or "")
        material = dict(r); material.pop("learning_record_fingerprint", None)
        if r.get("schema_version") != 1: reasons.append("schema_version")
        if len(expected) != 64: reasons.append("learning_record_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected: reasons.append("learning_record_fingerprint_mismatch")
        if len(str(r.get("head_sha") or "")) != 40: reasons.append("head_sha_required")
        if int(r.get("run_id") or 0) <= 0: reasons.append("run_id_required")
        if int(r.get("run_number") or 0) <= 0: reasons.append("run_number_required")
        if r.get("status") != "completed": reasons.append("status_must_be_completed")
        conclusion = str(r.get("conclusion") or "")
        expected_outcome = "ci_validation_success" if conclusion == "success" else "ci_validation_failure"
        if r.get("outcome") != expected_outcome: reasons.append("outcome_false_claim")
        if conclusion == "failure" and not str(r.get("failed_step") or ""): reasons.append("failed_step_required_for_failure")
        identity = {"run_id": int(r.get("run_id") or 0), "run_number": int(r.get("run_number") or 0), "head_sha": str(r.get("head_sha") or ""), "workflow_name": str(r.get("workflow_name") or ""), "conclusion": conclusion, "failed_step": str(r.get("failed_step") or "")}
        if len(str(r.get("dedupe_key") or "")) != 64: reasons.append("dedupe_key_required")
        elif _sha256(_canonical(identity)) != r["dedupe_key"]: reasons.append("dedupe_key_mismatch")
        if r.get("recommended_next_safe_action_advisory_only") is not True: reasons.append("next_safe_action_must_be_advisory")
        for key in ("commands_executed_by_component", "files_modified_by_component", "github_writes_performed_by_component", "execution_authority", "staging_authority", "push_authority", "merge_authority", "promotion_authority"):
            if r.get(key) is not False: reasons.append(key + "_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
