from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib
import json

class MergedLineageStableParentSelectorError(ValueError):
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

class MergedLineageStableParentSelector:
    """
    Select the newest verified stable parent while preferring exact-SHA
    verified merged lineage over an equivalent unmerged candidate when
    validation number and validation run are tied.

    This does not let merge status override newer successful validation:
    validation number remains the first rank and validation run remains second.
    The merged-lineage preference is only a tie-breaker after those facts.

    Evidence-only. No Git or repository action is performed.
    """

    VERIFIED_SOURCES = {"verified_merge_commit", "verified_candidate"}

    @staticmethod
    def _verify_guard(guard):
        g = dict(guard or {})
        reasons = []

        fp = str(g.get("repository_verification_guard_fingerprint") or "")
        material = dict(g)
        material.pop("repository_verification_guard_fingerprint", None)

        if g.get("schema_version") != 1:
            reasons.append("guard_schema_version")
        if len(fp) != 64:
            reasons.append("guard_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("guard_fingerprint_mismatch")

        if len(str(g.get("candidate_sha") or "")) != 40:
            reasons.append("candidate_sha_required")
        if g.get("status") != "completed":
            reasons.append("status_must_be_completed")
        if g.get("conclusion") != "success":
            reasons.append("conclusion_must_be_success")
        if g.get("classification") != "verified_stable":
            reasons.append("classification_must_be_verified_stable")
        if g.get("eligible_as_stable_parent") is not True:
            reasons.append("stable_parent_eligibility_required")
        if int(g.get("validation_number") or 0) <= 0:
            reasons.append("validation_number_required")
        if int(g.get("validation_run") or 0) <= 0:
            reasons.append("validation_run_required")

        source = str(g.get("source_kind") or "verified_candidate")
        if source not in MergedLineageStableParentSelector.VERIFIED_SOURCES:
            reasons.append("source_kind_invalid")
        if source == "verified_merge_commit":
            if len(str(g.get("source_merge_commit_verification_fingerprint") or "")) != 64:
                reasons.append("source_merge_verification_fingerprint_required")

        if g.get("decision_advisory_only") is not True:
            reasons.append("decision_advisory_only_required")
        for key in ("repository_action_performed", "promotion_performed"):
            if g.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _source_rank(guard):
        return 1 if str(guard.get("source_kind") or "verified_candidate") == "verified_merge_commit" else 0

    def select(self, guards, *, component_version):
        rows = [dict(x or {}) for x in (guards or [])]
        reasons = []

        if not rows:
            reasons.append("guard_set_required")
        if len(rows) > 128:
            reasons.append("guard_set_too_large")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        seen = set()
        for row in rows:
            reasons.extend(self._verify_guard(row))
            sha = str(row.get("candidate_sha") or "")
            if sha in seen:
                reasons.append("duplicate_candidate_sha")
            seen.add(sha)

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise MergedLineageStableParentSelectorError("|".join(reasons))

        selected = max(
            rows,
            key=lambda row: (
                int(row["validation_number"]),
                int(row["validation_run"]),
                self._source_rank(row),
                str(row["candidate_sha"]),
            ),
        )

        result = {
            "schema_version": 1,
            "component_version": str(component_version),
            "decision_kind": "merged_lineage_stable_parent_selection",
            "candidate_count": len(rows),
            "selected_parent_sha": selected["candidate_sha"],
            "selected_validation_number": int(selected["validation_number"]),
            "selected_validation_run": int(selected["validation_run"]),
            "selected_source_kind":
                str(selected.get("source_kind") or "verified_candidate"),
            "selected_source_rank": self._source_rank(selected),
            "ranking_rule":
                "validation_number_then_run_then_verified_merge_lineage_then_sha",
            "newer_validation_always_outranks_merge_preference": True,
            "verified_merge_preferred_only_on_validation_tie": True,
            "exact_sha_success_required": True,
            "decision_advisory_only": True,
            "repository_action_performed": False,
            "promotion_performed": False,
        }
        result["stable_parent_selection_fingerprint"] = _sha256(
            _canonical(result)
        )
        return result

    @staticmethod
    def verify(result):
        r = dict(result or {})
        reasons = []

        fp = str(r.get("stable_parent_selection_fingerprint") or "")
        material = dict(r)
        material.pop("stable_parent_selection_fingerprint", None)

        if r.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("stable_parent_selection_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("stable_parent_selection_fingerprint_mismatch")

        if len(str(r.get("selected_parent_sha") or "")) != 40:
            reasons.append("selected_parent_sha_required")
        if r.get("ranking_rule") != (
            "validation_number_then_run_then_verified_merge_lineage_then_sha"
        ):
            reasons.append("ranking_rule_mismatch")
        if r.get("selected_source_kind") not in {
            "verified_candidate",
            "verified_merge_commit",
        }:
            reasons.append("selected_source_kind_invalid")

        for key in (
            "newer_validation_always_outranks_merge_preference",
            "verified_merge_preferred_only_on_validation_tie",
            "exact_sha_success_required",
            "decision_advisory_only",
        ):
            if r.get(key) is not True:
                reasons.append(key + "_required")

        for key in ("repository_action_performed", "promotion_performed"):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
