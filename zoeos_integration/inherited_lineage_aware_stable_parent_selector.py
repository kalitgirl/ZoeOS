from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json


class InheritedLineageAwareStableParentSelectorError(ValueError):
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


class InheritedLineageAwareStableParentSelector:
    """
    Select the newest verified stable parent while validating both current
    candidate provenance and inherited lineage provenance.

    Ranking is intentionally unchanged:
      1. validation_number
      2. validation_run
      3. verified_merge_commit source preference
      4. candidate SHA for deterministic final tie-breaking

    Inherited provenance never outranks validation freshness. It is integrity
    evidence only, preventing repeated merge cycles from silently corrupting or
    flattening the source chain.
    """

    ALLOWED_SOURCES = {"verified_candidate", "verified_merge_commit"}

    @staticmethod
    def _source_rank(source: str) -> int:
        return 1 if source == "verified_merge_commit" else 0

    @classmethod
    def _verify_guard(cls, guard):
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
        source_rank = int(g.get("source_rank") or cls._source_rank(source))
        if source not in cls.ALLOWED_SOURCES:
            reasons.append("source_kind_invalid")
        if source_rank != cls._source_rank(source):
            reasons.append("source_rank_mismatch")
        if source == "verified_merge_commit":
            if len(
                str(
                    g.get("source_merge_commit_verification_fingerprint")
                    or ""
                )
            ) != 64:
                reasons.append(
                    "source_merge_verification_fingerprint_required"
                )

        inherited_present = (
            "inherited_source_kind" in g
            or "inherited_source_rank" in g
            or "inherited_source_identity_preserved" in g
        )
        if inherited_present:
            inherited_source = str(g.get("inherited_source_kind") or "")
            inherited_rank = int(g.get("inherited_source_rank") or 0)

            if inherited_source not in cls.ALLOWED_SOURCES:
                reasons.append("inherited_source_kind_invalid")
            elif inherited_rank != cls._source_rank(inherited_source):
                reasons.append("inherited_source_rank_mismatch")

            if g.get("inherited_source_identity_preserved") is not True:
                reasons.append(
                    "inherited_source_identity_preserved_required"
                )

            if source != "verified_merge_commit":
                reasons.append(
                    "inherited_provenance_requires_merge_result_source"
                )
            if (
                g.get("merge_result_reclassified_as_verified_merge_commit")
                is not True
            ):
                reasons.append(
                    "merge_result_reclassification_proof_required"
                )

        for key in (
            "missing_or_pending_is_not_success",
            "completed_non_success_is_not_success",
            "exact_sha_success_required",
            "decision_advisory_only",
        ):
            if g.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "repository_action_performed",
            "promotion_performed",
        ):
            if g.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return tuple(dict.fromkeys(reasons))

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
            raise InheritedLineageAwareStableParentSelectorError(
                "|".join(reasons)
            )

        selected = max(
            rows,
            key=lambda row: (
                int(row["validation_number"]),
                int(row["validation_run"]),
                self._source_rank(
                    str(row.get("source_kind") or "verified_candidate")
                ),
                str(row["candidate_sha"]),
            ),
        )

        source = str(
            selected.get("source_kind") or "verified_candidate"
        )
        inherited_present = "inherited_source_kind" in selected

        result = {
            "schema_version": 1,
            "component_version": str(component_version),
            "decision_kind":
                "inherited_lineage_aware_stable_parent_selection",
            "candidate_count": len(rows),
            "selected_parent_sha": selected["candidate_sha"],
            "selected_validation_number":
                int(selected["validation_number"]),
            "selected_validation_run":
                int(selected["validation_run"]),
            "selected_source_kind": source,
            "selected_source_rank": self._source_rank(source),
            "selected_has_inherited_lineage": inherited_present,
            "selected_inherited_source_kind":
                selected.get("inherited_source_kind"),
            "selected_inherited_source_rank":
                selected.get("inherited_source_rank"),
            "selected_inherited_source_identity_preserved":
                selected.get("inherited_source_identity_preserved"),
            "ranking_rule":
                "validation_number_then_run_then_verified_merge_lineage_then_sha",
            "inherited_lineage_is_integrity_only_not_rank_input": True,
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
            reasons.append(
                "stable_parent_selection_fingerprint_missing"
            )
        elif _sha256(_canonical(material)) != fp:
            reasons.append(
                "stable_parent_selection_fingerprint_mismatch"
            )

        source = str(r.get("selected_source_kind") or "")
        rank = int(r.get("selected_source_rank") or 0)
        if source not in InheritedLineageAwareStableParentSelector.ALLOWED_SOURCES:
            reasons.append("selected_source_kind_invalid")
        elif rank != InheritedLineageAwareStableParentSelector._source_rank(
            source
        ):
            reasons.append("selected_source_rank_mismatch")

        inherited = r.get("selected_has_inherited_lineage")
        if inherited is True:
            inherited_source = str(
                r.get("selected_inherited_source_kind") or ""
            )
            inherited_rank = int(
                r.get("selected_inherited_source_rank") or 0
            )
            if (
                inherited_source
                not in InheritedLineageAwareStableParentSelector.ALLOWED_SOURCES
            ):
                reasons.append(
                    "selected_inherited_source_kind_invalid"
                )
            elif inherited_rank != (
                InheritedLineageAwareStableParentSelector._source_rank(
                    inherited_source
                )
            ):
                reasons.append(
                    "selected_inherited_source_rank_mismatch"
                )
            if (
                r.get(
                    "selected_inherited_source_identity_preserved"
                )
                is not True
            ):
                reasons.append(
                    "selected_inherited_identity_preservation_required"
                )
        elif inherited is False:
            if (
                r.get("selected_inherited_source_kind") is not None
                or r.get("selected_inherited_source_rank") is not None
                or r.get(
                    "selected_inherited_source_identity_preserved"
                )
                is not None
            ):
                reasons.append(
                    "non_inherited_selection_must_not_claim_inherited_fields"
                )
        else:
            reasons.append("selected_has_inherited_lineage_required")

        if r.get("ranking_rule") != (
            "validation_number_then_run_then_verified_merge_lineage_then_sha"
        ):
            reasons.append("ranking_rule_mismatch")

        for key in (
            "inherited_lineage_is_integrity_only_not_rank_input",
            "newer_validation_always_outranks_merge_preference",
            "verified_merge_preferred_only_on_validation_tie",
            "exact_sha_success_required",
            "decision_advisory_only",
        ):
            if r.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "repository_action_performed",
            "promotion_performed",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
