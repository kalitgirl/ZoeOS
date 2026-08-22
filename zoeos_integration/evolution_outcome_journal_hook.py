from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json


class EvolutionOutcomeJournalHookError(ValueError):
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


class EvolutionOutcomeJournalHook:
    """
    Turn a tested ZoeOS change result into a deterministic learning journal entry.

    This is deliberately bounded. It does not modify code, run project commands,
    stage, commit, push, merge, or promote. It records what happened, adjusts a
    small confidence signal, and prepares a reusable next-safe-step hint.

    Confidence update:
      success  -> +0.08 * evidence_quality
      failure  -> -0.15 * evidence_quality
      rollback -> -0.22 * evidence_quality
    Values are clamped to [0, 1].
    """

    ALLOWED_OUTCOMES = {"success", "failure", "rollback"}

    @staticmethod
    def _bounded(value: float) -> float:
        return max(0.0, min(1.0, round(value, 6)))

    def record(
        self,
        *,
        change_id,
        component,
        from_version,
        to_version,
        outcome,
        evidence_quality,
        confidence_before,
        tests_run,
        failed_checks=None,
        rollback_performed=False,
        lesson,
        next_safe_step,
        component_version,
    ):
        reasons = []

        cid = str(change_id or "").strip()
        comp = str(component or "").strip()
        fv = str(from_version or "").strip()
        tv = str(to_version or "").strip()
        lesson_text = str(lesson or "").strip()
        next_step = str(next_safe_step or "").strip()

        if not cid:
            reasons.append("change_id_required")
        if not comp:
            reasons.append("component_required")
        if not fv:
            reasons.append("from_version_required")
        if not tv:
            reasons.append("to_version_required")
        if outcome not in self.ALLOWED_OUTCOMES:
            reasons.append("outcome_invalid")
        if not 0 <= float(evidence_quality) <= 1:
            reasons.append("evidence_quality_must_be_0_to_1")
        if not 0 <= float(confidence_before) <= 1:
            reasons.append("confidence_before_must_be_0_to_1")

        tests = [str(x).strip() for x in (tests_run or []) if str(x).strip()]
        failures = [
            str(x).strip()
            for x in (failed_checks or [])
            if str(x).strip()
        ]
        if not tests:
            reasons.append("tests_run_required")
        if not lesson_text:
            reasons.append("lesson_required")
        if not next_step:
            reasons.append("next_safe_step_required")
        if rollback_performed and outcome == "success":
            reasons.append("success_cannot_claim_rollback")
        if outcome == "failure" and not failures:
            reasons.append("failure_requires_failed_checks")
        if outcome == "rollback" and rollback_performed is not True:
            reasons.append("rollback_outcome_requires_rollback_performed")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise EvolutionOutcomeJournalHookError("|".join(reasons))

        quality = float(evidence_quality)
        before = float(confidence_before)
        if outcome == "success":
            delta = 0.08 * quality
        elif outcome == "failure":
            delta = -0.15 * quality
        else:
            delta = -0.22 * quality

        after = self._bounded(before + delta)

        entry = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "zoeos_evolution_outcome_journal_entry",
            "change_id": cid,
            "component": comp,
            "from_version": fv,
            "to_version": tv,
            "outcome": outcome,
            "evidence_quality": round(quality, 6),
            "confidence_before": round(before, 6),
            "confidence_delta": round(delta, 6),
            "confidence_after": after,
            "tests_run": tests,
            "failed_checks": failures,
            "rollback_performed": bool(rollback_performed),
            "lesson": lesson_text,
            "next_safe_step": next_step,
            "learning_signal_ready": True,
            "safe_for_future_proposal_ranking": True,
            "journal_only": True,
            "repository_action_performed": False,
            "code_modified": False,
            "project_command_executed": False,
            "staging_performed": False,
            "commit_created": False,
            "push_performed": False,
            "merge_performed": False,
            "promotion_performed": False,
        }
        entry["evolution_journal_fingerprint"] = _sha256(
            _canonical(entry)
        )
        return entry

    @staticmethod
    def verify(entry):
        e = dict(entry or {})
        reasons = []

        fp = str(e.get("evolution_journal_fingerprint") or "")
        material = dict(e)
        material.pop("evolution_journal_fingerprint", None)

        if e.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("evolution_journal_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("evolution_journal_fingerprint_mismatch")

        if e.get("outcome") not in EvolutionOutcomeJournalHook.ALLOWED_OUTCOMES:
            reasons.append("outcome_invalid")
        if not e.get("tests_run"):
            reasons.append("tests_run_required")
        if not e.get("lesson"):
            reasons.append("lesson_required")
        if not e.get("next_safe_step"):
            reasons.append("next_safe_step_required")
        if not 0 <= float(e.get("confidence_after", -1)) <= 1:
            reasons.append("confidence_after_out_of_range")

        for key in (
            "learning_signal_ready",
            "safe_for_future_proposal_ranking",
            "journal_only",
        ):
            if e.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "repository_action_performed",
            "code_modified",
            "project_command_executed",
            "staging_performed",
            "commit_created",
            "push_performed",
            "merge_performed",
            "promotion_performed",
        ):
            if e.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
