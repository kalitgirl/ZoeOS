from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib
import json

from .validation_outcome_learning_hook import ValidationOutcomeLearningHook

class ValidationLearningSummaryBuilderError(ValueError):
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

class ValidationLearningSummaryBuilder:
    """Aggregate verified validation-outcome learning records into deterministic proposal-learning context."""

    def build(self, records, *, component_version, next_step_guidance="Prefer one small reversible change with explicit tests and rollback."):
        rows = [dict(r or {}) for r in (records or [])]
        reasons = []
        if not rows:
            reasons.append("learning_records_required")
        if len(rows) > 256:
            reasons.append("learning_record_limit_exceeded")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        fingerprints = []
        success_count = 0
        failure_count = 0
        reusable_rules = []
        seen = set()
        for row in rows:
            verification = ValidationOutcomeLearningHook.verify(row)
            if not verification.ok:
                reasons.append("learning_record_not_verified")
                continue
            fp = str(row.get("validation_outcome_learning_fingerprint") or "")
            if fp in seen:
                reasons.append("duplicate_learning_fingerprint")
                continue
            seen.add(fp)
            fingerprints.append(fp)
            success_count += int(row.get("success_count_delta") or 0)
            failure_count += int(row.get("failure_count_delta") or 0)
            reusable_rules.extend(str(x).strip() for x in (row.get("reusable_lessons") or []) if str(x).strip())

        if rows and success_count + failure_count != len(rows):
            reasons.append("learning_count_deltas_inconsistent")
        if not reusable_rules:
            reasons.append("reusable_rules_required")
        guidance = str(next_step_guidance or "").strip()
        if not guidance:
            reasons.append("next_step_guidance_required")
        if reasons:
            raise ValidationLearningSummaryBuilderError("|".join(dict.fromkeys(reasons)))

        summary = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "zoeos_verified_evolution_learning_summary",
            "entry_count": len(rows),
            "success_count": success_count,
            "failure_count": failure_count,
            "reusable_rules": sorted(set(reusable_rules)),
            "source_entry_fingerprints": sorted(fingerprints),
            "next_step_guidance": guidance,
            "learning_only": True,
            "execution_authorized": False,
            "code_modified": False,
            "repository_action_performed": False,
            "network_action_performed": False,
            "project_command_executed": False,
        }
        summary["learning_summary_fingerprint"] = _sha256(_canonical(summary))
        return summary

    @staticmethod
    def verify(summary):
        value = dict(summary or {})
        reasons = []
        fp = str(value.get("learning_summary_fingerprint") or "")
        material = dict(value)
        material.pop("learning_summary_fingerprint", None)
        if value.get("schema_version") != 1:
            reasons.append("schema_version")
        if value.get("record_kind") != "zoeos_verified_evolution_learning_summary":
            reasons.append("record_kind")
        if len(fp) != 64:
            reasons.append("learning_summary_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("learning_summary_fingerprint_mismatch")
        entry_count = int(value.get("entry_count") or 0)
        success_count = int(value.get("success_count") or 0)
        failure_count = int(value.get("failure_count") or 0)
        if entry_count <= 0:
            reasons.append("entry_count_required")
        if success_count + failure_count != entry_count:
            reasons.append("summary_counts_inconsistent")
        if len(value.get("source_entry_fingerprints") or []) != entry_count:
            reasons.append("source_entry_fingerprints_inconsistent")
        if not value.get("reusable_rules"):
            reasons.append("reusable_rules_required")
        if value.get("learning_only") is not True:
            reasons.append("learning_only_required")
        if value.get("execution_authorized") is not False:
            reasons.append("execution_authorized_must_be_false")
        for key in ("code_modified", "repository_action_performed", "network_action_performed", "project_command_executed"):
            if value.get(key) is not False:
                reasons.append(key + "_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
