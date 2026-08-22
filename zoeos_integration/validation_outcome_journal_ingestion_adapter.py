from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json


class ValidationOutcomeJournalIngestionAdapterError(ValueError):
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


class ValidationOutcomeJournalIngestionAdapter:
    """
    Convert completed exact-head repository-validation evidence directly into
    ZoeOS's canonical evolution outcome journal format.

    This adapter closes the learning loop without granting execution authority.
    It preserves:
    - repository identity;
    - workflow identity;
    - exact validated head SHA;
    - workflow run id/number;
    - success/failure conclusion;
    - confidence calibration inputs;
    - a deterministic provenance fingerprint.

    It performs no network action, project command, repository mutation, merge,
    release, or promotion.
    """

    ALLOWED_CONCLUSIONS = {"success", "failure"}

    @staticmethod
    def _validate_evidence(e):
        e = dict(e or {})
        reasons = []

        for key in ("repository_full_name", "workflow_name", "head_sha"):
            if not str(e.get(key) or "").strip():
                reasons.append(key + "_required")

        if len(str(e.get("head_sha") or "")) != 40:
            reasons.append("head_sha_must_be_40_hex")
        else:
            try:
                int(str(e["head_sha"]), 16)
            except ValueError:
                reasons.append("head_sha_must_be_hex")

        if e.get("status") != "completed":
            reasons.append("validation_not_completed")

        conclusion = str(e.get("conclusion") or "")
        if conclusion not in ValidationOutcomeJournalIngestionAdapter.ALLOWED_CONCLUSIONS:
            reasons.append("validation_conclusion_unsupported")

        for key in ("run_id", "run_number"):
            value = e.get(key)
            if not isinstance(value, int) or value <= 0:
                reasons.append(key + "_required")

        return tuple(dict.fromkeys(reasons))

    def ingest(
        self,
        evidence,
        *,
        from_version,
        to_version,
        confidence_before,
        component_version,
    ):
        e = dict(evidence or {})
        reasons = list(self._validate_evidence(e))

        if not str(from_version or "").strip():
            reasons.append("from_version_required")
        if not str(to_version or "").strip():
            reasons.append("to_version_required")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        before = float(confidence_before)
        if not 0 <= before <= 1:
            reasons.append("confidence_before_must_be_0_to_1")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise ValidationOutcomeJournalIngestionAdapterError("|".join(reasons))

        success = e["conclusion"] == "success"
        evidence_quality = 1.0
        delta = 0.08 if success else -0.15
        after = max(0.0, min(1.0, round(before + delta, 6)))

        provenance = {
            "repository_full_name": str(e["repository_full_name"]),
            "workflow_name": str(e["workflow_name"]),
            "exact_head_sha": str(e["head_sha"]),
            "validation_run_id": int(e["run_id"]),
            "validation_run_number": int(e["run_number"]),
            "validation_status": "completed",
            "validation_conclusion": str(e["conclusion"]),
        }
        provenance["validation_provenance_fingerprint"] = _sha256(
            _canonical(provenance)
        )

        failed_checks = []
        if not success:
            failed_checks = [
                f"{e['workflow_name']} run #{e['run_number']} failed on exact head {e['head_sha']}"
            ]

        entry = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "zoeos_evolution_outcome_journal_entry",
            "change_id": (
                f"validation:{e['repository_full_name']}:{e['head_sha']}:{e['run_id']}"
            ),
            "component": "Zoe Cognitive Core",
            "from_version": str(from_version),
            "to_version": str(to_version),
            "outcome": "success" if success else "failure",
            "evidence_quality": evidence_quality,
            "confidence_before": round(before, 6),
            "confidence_delta": delta,
            "confidence_after": after,
            "tests_run": [
                f"{e['workflow_name']} exact-head repository validation"
            ],
            "failed_checks": failed_checks,
            "rollback_performed": False,
            "lesson": (
                "Exact-head repository validation passed; retain this change as positive evolution evidence."
                if success
                else
                "Exact-head repository validation failed; reduce confidence in similar changes until corrective validation succeeds."
            ),
            "next_safe_step": (
                "Persist this verified success in the append-only evolution journal and allow future proposal ranking to use it."
                if success
                else
                "Persist this verified failure, inspect the failing validation, and prefer a smaller reversible corrective proposal."
            ),
            "validation_provenance": provenance,
            "learning_signal_ready": True,
            "safe_for_future_proposal_ranking": True,
            "journal_only": True,
            "network_action_performed": False,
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

        provenance = dict(e.get("validation_provenance") or {})
        pfp = str(provenance.get("validation_provenance_fingerprint") or "")
        pmaterial = dict(provenance)
        pmaterial.pop("validation_provenance_fingerprint", None)
        if len(pfp) != 64:
            reasons.append("validation_provenance_fingerprint_missing")
        elif _sha256(_canonical(pmaterial)) != pfp:
            reasons.append("validation_provenance_fingerprint_mismatch")

        if e.get("outcome") not in {"success", "failure"}:
            reasons.append("outcome_invalid")

        for key in (
            "learning_signal_ready",
            "safe_for_future_proposal_ranking",
            "journal_only",
        ):
            if e.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "network_action_performed",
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
