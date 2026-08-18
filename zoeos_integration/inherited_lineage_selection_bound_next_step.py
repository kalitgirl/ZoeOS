from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json
import re


class InheritedLineageSelectionBoundNextStepError(ValueError):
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


class InheritedLineageSelectionBoundNextStep:
    """
    Bind an inherited-lineage-aware stable-parent selection into the next safe
    ZoeOS branch preparation.

    The exact selected parent remains the only allowed branch base. Current
    candidate provenance and inherited provenance are both fingerprinted into
    the preparation when present, but inherited provenance remains integrity
    metadata and never affects branch-base choice or validation-first ranking.

    Preparation-only. No branch, file, Git, push, merge, or promotion action.
    """

    SAFE_STEP = re.compile(r"^[a-z0-9][a-z0-9.-]{2,79}$")
    ALLOWED_SOURCES = {"verified_candidate", "verified_merge_commit"}

    @staticmethod
    def _source_rank(source: str) -> int:
        return 1 if source == "verified_merge_commit" else 0

    @classmethod
    def _verify_selection(cls, selection):
        s = dict(selection or {})
        reasons = []

        fp = str(s.get("stable_parent_selection_fingerprint") or "")
        material = dict(s)
        material.pop("stable_parent_selection_fingerprint", None)

        if s.get("schema_version") != 1:
            reasons.append("selection_schema_version")
        if len(fp) != 64:
            reasons.append("stable_parent_selection_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("stable_parent_selection_fingerprint_mismatch")

        parent = str(s.get("selected_parent_sha") or "")
        if len(parent) != 40:
            reasons.append("selected_parent_sha_required")

        source = str(s.get("selected_source_kind") or "")
        rank = int(s.get("selected_source_rank") or 0)
        if source not in cls.ALLOWED_SOURCES:
            reasons.append("selected_source_kind_invalid")
        elif rank != cls._source_rank(source):
            reasons.append("selected_source_rank_mismatch")

        inherited = s.get("selected_has_inherited_lineage")
        if inherited is True:
            inherited_source = str(
                s.get("selected_inherited_source_kind") or ""
            )
            inherited_rank = int(
                s.get("selected_inherited_source_rank") or 0
            )
            if inherited_source not in cls.ALLOWED_SOURCES:
                reasons.append("selected_inherited_source_kind_invalid")
            elif inherited_rank != cls._source_rank(inherited_source):
                reasons.append("selected_inherited_source_rank_mismatch")
            if (
                s.get("selected_inherited_source_identity_preserved")
                is not True
            ):
                reasons.append(
                    "selected_inherited_identity_preservation_required"
                )
            if source != "verified_merge_commit":
                reasons.append(
                    "inherited_lineage_requires_merge_result_source"
                )
        elif inherited is False:
            if (
                s.get("selected_inherited_source_kind") is not None
                or s.get("selected_inherited_source_rank") is not None
                or s.get(
                    "selected_inherited_source_identity_preserved"
                )
                is not None
            ):
                reasons.append(
                    "non_inherited_selection_must_not_claim_inherited_fields"
                )
        else:
            reasons.append("selected_has_inherited_lineage_required")

        if s.get("ranking_rule") != (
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
            if s.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "repository_action_performed",
            "promotion_performed",
        ):
            if s.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return tuple(dict.fromkeys(reasons))

    def build(
        self,
        selection,
        *,
        step_id,
        step_summary,
        expected_artifact_version,
        component_version,
    ):
        s = dict(selection or {})
        reasons = list(self._verify_selection(s))

        sid = str(step_id or "").strip()
        summary = str(step_summary or "").strip()
        artifact_version = str(expected_artifact_version or "").strip()

        if not self.SAFE_STEP.fullmatch(sid):
            reasons.append("safe_step_id_required")
        if not summary:
            reasons.append("step_summary_required")
        if len(summary) > 300:
            reasons.append("step_summary_too_long")
        if not artifact_version:
            reasons.append("expected_artifact_version_required")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise InheritedLineageSelectionBoundNextStepError(
                "|".join(reasons)
            )

        parent = str(s["selected_parent_sha"])
        inherited = bool(s["selected_has_inherited_lineage"])

        preparation = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind":
                "inherited_lineage_selection_bound_next_step",
            "stable_parent_selection_fingerprint":
                s["stable_parent_selection_fingerprint"],
            "selected_parent_sha": parent,
            "selected_validation_number":
                int(s["selected_validation_number"]),
            "selected_validation_run":
                int(s["selected_validation_run"]),
            "selected_source_kind": s["selected_source_kind"],
            "selected_source_rank": int(s["selected_source_rank"]),
            "selected_has_inherited_lineage": inherited,
            "selected_inherited_source_kind":
                s.get("selected_inherited_source_kind"),
            "selected_inherited_source_rank":
                s.get("selected_inherited_source_rank"),
            "selected_inherited_source_identity_preserved":
                s.get(
                    "selected_inherited_source_identity_preserved"
                ),
            "current_and_inherited_provenance_preserved": True,
            "inherited_lineage_is_integrity_only_not_branch_base_input": True,
            "ranking_rule": s["ranking_rule"],
            "step_id": sid,
            "step_summary": summary,
            "expected_artifact_version": artifact_version,
            "suggested_branch_name": "agent/" + sid.replace(".", "-"),
            "branch_base_sha": parent,
            "branch_base_must_equal_selected_parent": True,
            "selection_revalidation_required": True,
            "current_source_identity_must_be_preserved": True,
            "inherited_source_identity_must_be_preserved_when_present": True,
            "preparation_only": True,
            "branch_created": False,
            "files_modified": False,
            "repository_action_performed": False,
            "push_performed": False,
            "merge_performed": False,
            "promotion_performed": False,
        }
        preparation["inherited_lineage_next_step_fingerprint"] = (
            _sha256(_canonical(preparation))
        )
        return preparation

    @classmethod
    def verify(cls, preparation):
        p = dict(preparation or {})
        reasons = []

        fp = str(p.get("inherited_lineage_next_step_fingerprint") or "")
        material = dict(p)
        material.pop("inherited_lineage_next_step_fingerprint", None)

        if p.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append(
                "inherited_lineage_next_step_fingerprint_missing"
            )
        elif _sha256(_canonical(material)) != fp:
            reasons.append(
                "inherited_lineage_next_step_fingerprint_mismatch"
            )

        if p.get("branch_base_sha") != p.get("selected_parent_sha"):
            reasons.append("branch_base_must_equal_selected_parent")

        source = str(p.get("selected_source_kind") or "")
        rank = int(p.get("selected_source_rank") or 0)
        if source not in cls.ALLOWED_SOURCES:
            reasons.append("selected_source_kind_invalid")
        elif rank != cls._source_rank(source):
            reasons.append("selected_source_rank_mismatch")

        inherited = p.get("selected_has_inherited_lineage")
        if inherited is True:
            inherited_source = str(
                p.get("selected_inherited_source_kind") or ""
            )
            inherited_rank = int(
                p.get("selected_inherited_source_rank") or 0
            )
            if inherited_source not in cls.ALLOWED_SOURCES:
                reasons.append("selected_inherited_source_kind_invalid")
            elif inherited_rank != cls._source_rank(inherited_source):
                reasons.append("selected_inherited_source_rank_mismatch")
            if (
                p.get("selected_inherited_source_identity_preserved")
                is not True
            ):
                reasons.append(
                    "selected_inherited_identity_preservation_required"
                )
        elif inherited is False:
            if (
                p.get("selected_inherited_source_kind") is not None
                or p.get("selected_inherited_source_rank") is not None
                or p.get(
                    "selected_inherited_source_identity_preserved"
                )
                is not None
            ):
                reasons.append(
                    "non_inherited_selection_must_not_claim_inherited_fields"
                )
        else:
            reasons.append("selected_has_inherited_lineage_required")

        for key in (
            "current_and_inherited_provenance_preserved",
            "inherited_lineage_is_integrity_only_not_branch_base_input",
            "branch_base_must_equal_selected_parent",
            "selection_revalidation_required",
            "current_source_identity_must_be_preserved",
            "inherited_source_identity_must_be_preserved_when_present",
            "preparation_only",
        ):
            if p.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "branch_created",
            "files_modified",
            "repository_action_performed",
            "push_performed",
            "merge_performed",
            "promotion_performed",
        ):
            if p.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
