from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json
import re


class MergedLineageSelectionBoundNextStepError(ValueError):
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


class MergedLineageSelectionBoundNextStep:
    """
    Bind a merged-lineage-aware stable-parent selection directly into the next
    safe ZoeOS work preparation.

    The selected parent SHA becomes the only allowed future branch base.
    The selector's source kind and source rank are preserved so a verified
    merge-lineage choice cannot be silently downgraded to an unmerged
    candidate after selection.

    Preparation-only. Performs no branch, file, Git, push, merge, or promotion.
    """

    SAFE_STEP = re.compile(r"^[a-z0-9][a-z0-9.-]{2,79}$")

    @staticmethod
    def _verify_selection(selection):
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

        if len(str(s.get("selected_parent_sha") or "")) != 40:
            reasons.append("selected_parent_sha_required")

        source = str(s.get("selected_source_kind") or "")
        rank = int(s.get("selected_source_rank") or 0)
        if source not in {"verified_candidate", "verified_merge_commit"}:
            reasons.append("selected_source_kind_invalid")
        if source == "verified_merge_commit" and rank != 1:
            reasons.append("verified_merge_source_rank_must_be_one")
        if source == "verified_candidate" and rank != 0:
            reasons.append("verified_candidate_source_rank_must_be_zero")

        if s.get("ranking_rule") != (
            "validation_number_then_run_then_verified_merge_lineage_then_sha"
        ):
            reasons.append("ranking_rule_mismatch")

        for key in (
            "newer_validation_always_outranks_merge_preference",
            "verified_merge_preferred_only_on_validation_tie",
            "exact_sha_success_required",
            "decision_advisory_only",
        ):
            if s.get(key) is not True:
                reasons.append(key + "_required")

        for key in ("repository_action_performed", "promotion_performed"):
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
            raise MergedLineageSelectionBoundNextStepError("|".join(reasons))

        parent = str(s["selected_parent_sha"])
        source = str(s["selected_source_kind"])
        rank = int(s["selected_source_rank"])

        preparation = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "merged_lineage_selection_bound_next_step",
            "stable_parent_selection_fingerprint":
                s["stable_parent_selection_fingerprint"],
            "selected_parent_sha": parent,
            "selected_validation_number":
                int(s.get("selected_validation_number") or 0),
            "selected_validation_run":
                int(s.get("selected_validation_run") or 0),
            "selected_source_kind": source,
            "selected_source_rank": rank,
            "merged_lineage_choice_preserved":
                source == "verified_merge_commit",
            "ranking_rule": s["ranking_rule"],
            "step_id": sid,
            "step_summary": summary,
            "expected_artifact_version": artifact_version,
            "suggested_branch_name": "agent/" + sid.replace(".", "-"),
            "branch_base_sha": parent,
            "branch_base_must_equal_selected_parent": True,
            "selection_source_kind_must_be_preserved": True,
            "selection_source_rank_must_be_preserved": True,
            "selection_revalidation_required": True,
            "preparation_only": True,
            "branch_created": False,
            "files_modified": False,
            "repository_action_performed": False,
            "push_performed": False,
            "merge_performed": False,
            "promotion_performed": False,
        }
        preparation["merged_lineage_next_step_fingerprint"] = _sha256(
            _canonical(preparation)
        )
        return preparation

    @staticmethod
    def verify(preparation):
        p = dict(preparation or {})
        reasons = []

        fp = str(p.get("merged_lineage_next_step_fingerprint") or "")
        material = dict(p)
        material.pop("merged_lineage_next_step_fingerprint", None)

        if p.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("merged_lineage_next_step_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("merged_lineage_next_step_fingerprint_mismatch")

        if p.get("branch_base_sha") != p.get("selected_parent_sha"):
            reasons.append("branch_base_must_equal_selected_parent")

        source = str(p.get("selected_source_kind") or "")
        rank = int(p.get("selected_source_rank") or 0)
        if source == "verified_merge_commit":
            if rank != 1:
                reasons.append("verified_merge_source_rank_must_be_one")
            if p.get("merged_lineage_choice_preserved") is not True:
                reasons.append("merged_lineage_choice_must_be_preserved")
        elif source == "verified_candidate":
            if rank != 0:
                reasons.append("verified_candidate_source_rank_must_be_zero")
            if p.get("merged_lineage_choice_preserved") is not False:
                reasons.append("candidate_choice_must_not_claim_merge_lineage")
        else:
            reasons.append("selected_source_kind_invalid")

        for key in (
            "branch_base_must_equal_selected_parent",
            "selection_source_kind_must_be_preserved",
            "selection_source_rank_must_be_preserved",
            "selection_revalidation_required",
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
