from __future__ import annotations

import hashlib
import json
from collections import Counter


class ExecutorOutcomeLearningSummaryError(ValueError):
    pass


def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _fingerprint(value):
    return hashlib.sha256(_canonical(value)).hexdigest()


class ExecutorOutcomeLearningSummaryBuilder:
    """Aggregate verified executor-outcome learning into reusable next-step guidance."""

    @staticmethod
    def verify_record(record):
        value = dict(record or {})
        fp = str(value.get("learning_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("learning_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_executor_outcome_learning":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("learning_only") is not True:
            return False
        if not value.get("learned_rules"):
            return False
        if value.get("success") is not True and value.get("success") is not False:
            return False

        return all(
            value.get(key) is False
            for key in (
                "execution_authorized",
                "repository_mutation_authorized",
                "network_authorized",
                "push_authorized",
                "merge_authorized",
                "release_authorized",
            )
        )

    def build(self, records, *, component_version):
        rows = [dict(r or {}) for r in (records or [])]
        if not rows:
            raise ExecutorOutcomeLearningSummaryError("records_required")

        version = str(component_version or "").strip()
        if not version:
            raise ExecutorOutcomeLearningSummaryError("component_version_required")

        if any(not self.verify_record(row) for row in rows):
            raise ExecutorOutcomeLearningSummaryError("unverified_learning_record")

        fingerprints = [row["learning_fingerprint"] for row in rows]
        if len(set(fingerprints)) != len(fingerprints):
            raise ExecutorOutcomeLearningSummaryError("duplicate_learning_record")

        successes = sum(1 for row in rows if row["success"] is True)
        failures = len(rows) - successes
        rule_counts = Counter(
            str(rule).strip()
            for row in rows
            for rule in row.get("learned_rules", [])
            if str(rule).strip()
        )
        files = sorted({
            str(path).strip()
            for row in rows
            for path in row.get("files", [])
            if str(path).strip()
        })
        tests = sorted({
            str(test).strip()
            for row in rows
            for test in row.get("tests", [])
            if str(test).strip()
        })

        ranked_rules = [
            {"rule": rule, "count": count}
            for rule, count in sorted(rule_counts.items(), key=lambda item: (-item[1], item[0]))
        ]

        reusable_rules = [item["rule"] for item in ranked_rules]
        guidance = []
        if failures:
            guidance.append(
                "Prioritize fresh inspection before reusing any candidate associated with failed or rolled-back outcomes."
            )
        if successes:
            guidance.append(
                "Preserve bounded scope and declared validation tests when project context matches successful outcomes."
            )
        if ranked_rules:
            guidance.append(
                f"Apply the most frequently observed rule first: {ranked_rules[0]['rule']} ({ranked_rules[0]['count']} observations)."
            )

        summary = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_verified_evolution_learning_summary",
            "entry_count": len(rows),
            "success_count": successes,
            "failure_count": failures,
            "reusable_rules": reusable_rules,
            "source_entry_fingerprints": sorted(fingerprints),
            "observed_files": files,
            "observed_tests": tests,
            "ranked_rules": ranked_rules,
            "next_step_guidance": " ".join(guidance),
            "source_kind": "executor_outcome_learning",
            "learning_only": True,
            "execution_authorized": False,
            "code_modified": False,
            "repository_action_performed": False,
            "network_action_performed": False,
            "project_command_executed": False,
        }
        summary["learning_summary_fingerprint"] = _fingerprint(summary)
        return summary

    @staticmethod
    def verify(summary):
        value = dict(summary or {})
        fp = str(value.get("learning_summary_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("learning_summary_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_verified_evolution_learning_summary":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False

        count = int(value.get("entry_count") or 0)
        success = int(value.get("success_count") or 0)
        failure = int(value.get("failure_count") or 0)
        fingerprints = list(value.get("source_entry_fingerprints") or [])

        if count <= 0 or success + failure != count:
            return False
        if len(fingerprints) != count or len(set(fingerprints)) != count:
            return False
        if not value.get("reusable_rules"):
            return False
        if value.get("source_kind") != "executor_outcome_learning":
            return False
        if value.get("learning_only") is not True:
            return False

        return all(
            value.get(key) is False
            for key in (
                "execution_authorized",
                "code_modified",
                "repository_action_performed",
                "network_action_performed",
                "project_command_executed",
            )
        )
