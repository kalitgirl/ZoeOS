from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json


class MergedLineageStableParentGuardAdapterError(ValueError):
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


class MergedLineageStableParentGuardAdapter:
    """
    Close the self-orchestration loop by adapting an exact-SHA validated merge
    commit into the repository-verification guard contract used by stable-parent
    selection.

    The new candidate is always marked source_kind=verified_merge_commit because
    the candidate SHA is the resulting merge commit. The lineage that led into
    the merge is preserved separately as inherited_source_kind/rank, preventing
    provenance flattening.

    Evidence-only. Performs no repository mutation.
    """

    @staticmethod
    def _verify_merge_decision(decision):
        d = dict(decision or {})
        reasons = []

        fp = str(d.get("merge_commit_verification_fingerprint") or "")
        material = dict(d)
        material.pop("merge_commit_verification_fingerprint", None)

        if d.get("schema_version") != 1:
            reasons.append("merge_decision_schema_version")
        if len(fp) != 64:
            reasons.append("merge_commit_verification_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("merge_commit_verification_fingerprint_mismatch")

        if d.get("validation_candidate_sha") != d.get("merge_commit_sha"):
            reasons.append("validation_sha_must_equal_merge_commit")
        if d.get("validation_status") != "completed":
            reasons.append("validation_status_must_be_completed")
        if d.get("validation_conclusion") != "success":
            reasons.append("validation_conclusion_must_be_success")

        inherited_source = str(d.get("selected_source_kind") or "")
        inherited_rank = int(d.get("selected_source_rank") or 0)
        if inherited_source == "verified_merge_commit":
            if inherited_rank != 1:
                reasons.append("verified_merge_source_rank_must_be_one")
            if d.get("merged_lineage_choice_preserved") is not True:
                reasons.append("merged_lineage_choice_must_be_preserved")
        elif inherited_source == "verified_candidate":
            if inherited_rank != 0:
                reasons.append("verified_candidate_source_rank_must_be_zero")
            if d.get("merged_lineage_choice_preserved") is not False:
                reasons.append("candidate_choice_must_not_claim_merge_lineage")
        else:
            reasons.append("selected_source_kind_invalid")

        for key in (
            "selection_source_identity_preserved_through_merge_commit_verification",
            "merge_commit_exact_sha_verified",
            "repository_validation_completed_success",
            "eligible_as_future_stable_parent",
            "stable_parent_requires_exact_merge_sha",
            "decision_advisory_only",
        ):
            if d.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "repository_action_performed",
            "promotion_performed",
            "release_performed",
            "branch_deleted",
        ):
            if d.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return tuple(dict.fromkeys(reasons))

    def adapt(self, merge_decision, *, component_version):
        d = dict(merge_decision or {})
        reasons = list(self._verify_merge_decision(d))

        merge_sha = str(d.get("merge_commit_sha") or "")
        validation_run = int(d.get("validation_run") or 0)
        validation_number = int(d.get("validation_number") or 0)

        if len(merge_sha) != 40:
            reasons.append("merge_commit_sha_required")
        if validation_run <= 0:
            reasons.append("validation_run_required")
        if validation_number <= 0:
            reasons.append("validation_number_required")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise MergedLineageStableParentGuardAdapterError("|".join(reasons))

        inherited_source = str(d["selected_source_kind"])
        inherited_rank = int(d["selected_source_rank"])

        guard = {
            "schema_version": 1,
            "component_version": str(component_version),
            "decision_kind": "repository_verification_state_guard",
            "candidate_sha": merge_sha,
            "status": "completed",
            "conclusion": "success",
            "validation_run": validation_run,
            "validation_number": validation_number,
            "reported_status_count": 1,
            "classification": "verified_stable",
            "eligible_as_stable_parent": True,
            "next_safe_action": "eligible_as_stable_parent",
            "missing_or_pending_is_not_success": True,
            "completed_non_success_is_not_success": True,
            "exact_sha_success_required": True,
            "decision_advisory_only": True,
            "repository_action_performed": False,
            "promotion_performed": False,
            "source_kind": "verified_merge_commit",
            "source_rank": 1,
            "source_merge_commit_verification_fingerprint":
                d["merge_commit_verification_fingerprint"],
            "source_pull_request_number": int(d.get("pull_request_number") or 0),
            "inherited_source_kind": inherited_source,
            "inherited_source_rank": inherited_rank,
            "inherited_source_identity_preserved": True,
            "merge_result_reclassified_as_verified_merge_commit": True,
        }
        guard["repository_verification_guard_fingerprint"] = _sha256(
            _canonical(guard)
        )
        return guard

    @staticmethod
    def verify(guard):
        g = dict(guard or {})
        reasons = []

        fp = str(g.get("repository_verification_guard_fingerprint") or "")
        material = dict(g)
        material.pop("repository_verification_guard_fingerprint", None)

        if g.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("repository_verification_guard_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("repository_verification_guard_fingerprint_mismatch")

        if g.get("status") != "completed":
            reasons.append("status_must_be_completed")
        if g.get("conclusion") != "success":
            reasons.append("conclusion_must_be_success")
        if g.get("classification") != "verified_stable":
            reasons.append("classification_must_be_verified_stable")
        if g.get("eligible_as_stable_parent") is not True:
            reasons.append("stable_parent_eligibility_required")
        if g.get("source_kind") != "verified_merge_commit":
            reasons.append("source_kind_must_be_verified_merge_commit")
        if int(g.get("source_rank") or 0) != 1:
            reasons.append("source_rank_must_be_one")
        if len(str(g.get("source_merge_commit_verification_fingerprint") or "")) != 64:
            reasons.append("source_merge_verification_fingerprint_required")

        inherited_source = str(g.get("inherited_source_kind") or "")
        inherited_rank = int(g.get("inherited_source_rank") or 0)
        if inherited_source == "verified_merge_commit":
            if inherited_rank != 1:
                reasons.append("inherited_verified_merge_rank_must_be_one")
        elif inherited_source == "verified_candidate":
            if inherited_rank != 0:
                reasons.append("inherited_verified_candidate_rank_must_be_zero")
        else:
            reasons.append("inherited_source_kind_invalid")

        for key in (
            "missing_or_pending_is_not_success",
            "completed_non_success_is_not_success",
            "exact_sha_success_required",
            "decision_advisory_only",
            "inherited_source_identity_preserved",
            "merge_result_reclassified_as_verified_merge_commit",
        ):
            if g.get(key) is not True:
                reasons.append(key + "_required")

        for key in ("repository_action_performed", "promotion_performed"):
            if g.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
