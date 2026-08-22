from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json
import re

class RecurringCIFailurePlannerError(ValueError):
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

class RecurringCIFailurePlanner:
    """
    Convert a fingerprint-valid v1.09 CI-learning summary into bounded,
    review-only CI-hardening proposals.

    This planner does not execute commands, modify files, call GitHub, stage,
    push, merge, release, or promote.
    """

    SAFE_STEP = re.compile(r"^[A-Za-z0-9 _./:+()'-]{1,160}$")

    @staticmethod
    def verify_summary(summary):
        s = dict(summary or {})
        reasons = []

        expected = str(s.get("summary_fingerprint") or "")
        material = dict(s)
        material.pop("summary_fingerprint", None)

        if s.get("schema_version") != 1:
            reasons.append("summary_schema_version")
        if len(expected) != 64:
            reasons.append("summary_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected:
            reasons.append("summary_fingerprint_mismatch")

        if s.get("dedupe_contract") != "dedupe_key":
            reasons.append("dedupe_contract_required")
        if s.get("eviction_policy") != "none_fail_closed_at_capacity":
            reasons.append("safe_eviction_policy_required")
        if s.get("replays_increase_recurrence") is not False:
            reasons.append("replay_recurrence_must_be_false")
        if s.get("next_safe_actions_are_advisory_only") is not True:
            reasons.append("next_safe_actions_must_be_advisory")

        for key in (
            "commands_executed_by_component",
            "files_modified_by_component",
            "github_writes_performed_by_component",
            "execution_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if s.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return tuple(dict.fromkeys(reasons))

    def build(
        self,
        summary,
        *,
        max_proposals=5,
        component_version,
    ):
        s = dict(summary or {})
        reasons = list(self.verify_summary(s))

        limit = int(max_proposals)
        if limit < 1 or limit > 20:
            reasons.append("max_proposals_must_be_between_1_and_20")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        recurring = list(s.get("recurring_failure_lessons") or [])
        proposals = []

        for lesson in recurring:
            row = dict(lesson or {})
            if row.get("outcome") != "ci_validation_failure":
                reasons.append("recurring_lesson_must_be_failure")
                continue

            count = int(row.get("distinct_run_count") or 0)
            threshold = max(2, int(s.get("recurrence_threshold") or 2))
            if count < threshold:
                reasons.append("recurring_lesson_below_threshold")
                continue

            lesson_key = str(row.get("lesson_key") or "")
            prefix = "ci_failure:"
            if not lesson_key.startswith(prefix):
                reasons.append("ci_failure_lesson_key_required")
                continue

            failed_step = lesson_key[len(prefix):]
            if not self.SAFE_STEP.fullmatch(failed_step):
                reasons.append("unsafe_failed_step_identity")
                continue

            proposal_id = "ci-hardening-" + _sha256(
                _canonical({
                    "summary_fingerprint": s["summary_fingerprint"],
                    "lesson_key": lesson_key,
                    "distinct_run_count": count,
                })
            )[:16]

            proposals.append({
                "proposal_id": proposal_id,
                "proposal_kind": "review_ci_hardening_for_recurring_failure",
                "source": "bounded_v109_ci_learning_summary",
                "summary_fingerprint": s["summary_fingerprint"],
                "lesson_key": lesson_key,
                "failed_step": failed_step,
                "distinct_run_count": count,
                "head_shas": sorted(dict.fromkeys(
                    str(x) for x in (row.get("head_shas") or [])
                )),
                "recommended_review_action":
                    "inspect recurring CI failure and prepare a bounded fix proposal",
                "required_review": True,
                "advisory_only": True,
                "executable": False,
                "commands": [],
                "execution_authority": False,
                "staging_authority": False,
                "push_authority": False,
                "merge_authority": False,
                "promotion_authority": False,
            })

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise RecurringCIFailurePlannerError("|".join(reasons))

        proposals.sort(
            key=lambda x: (-x["distinct_run_count"], x["proposal_id"])
        )
        proposals = proposals[:limit]

        result = {
            "schema_version": 1,
            "component_version": str(component_version),
            "summary_fingerprint": s["summary_fingerprint"],
            "max_proposals": limit,
            "candidate_count": len(recurring),
            "proposal_count": len(proposals),
            "proposals": proposals,
            "successful_ci_lessons_ignored": True,
            "replay_recurrence_inherited_as_false": True,
            "required_review": True,
            "advisory_only": True,
            "execution_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        result["planner_fingerprint"] = _sha256(_canonical(result))
        return result

    @staticmethod
    def verify(result):
        r = dict(result or {})
        reasons = []

        expected = str(r.get("planner_fingerprint") or "")
        material = dict(r)
        material.pop("planner_fingerprint", None)

        if r.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(expected) != 64:
            reasons.append("planner_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected:
            reasons.append("planner_fingerprint_mismatch")

        if r.get("successful_ci_lessons_ignored") is not True:
            reasons.append("successful_ci_lessons_must_be_ignored")
        if r.get("replay_recurrence_inherited_as_false") is not True:
            reasons.append("replay_contract_required")
        if r.get("required_review") is not True:
            reasons.append("required_review_must_be_true")
        if r.get("advisory_only") is not True:
            reasons.append("advisory_only_must_be_true")

        proposals = list(r.get("proposals") or [])
        if len(proposals) != int(r.get("proposal_count") or 0):
            reasons.append("proposal_count_mismatch")
        if len(proposals) > int(r.get("max_proposals") or 0):
            reasons.append("proposal_limit_exceeded")

        for proposal in proposals:
            p = dict(proposal or {})
            if p.get("required_review") is not True:
                reasons.append("proposal_review_required")
            if p.get("advisory_only") is not True:
                reasons.append("proposal_must_be_advisory")
            if p.get("executable") is not False:
                reasons.append("proposal_must_be_non_executable")
            if list(p.get("commands") or []):
                reasons.append("proposal_commands_must_be_empty")
            for key in (
                "execution_authority",
                "staging_authority",
                "push_authority",
                "merge_authority",
                "promotion_authority",
            ):
                if p.get(key) is not False:
                    reasons.append("proposal_" + key + "_must_be_false")

        for key in (
            "execution_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(
            not reasons,
            tuple(dict.fromkeys(reasons)),
        )
