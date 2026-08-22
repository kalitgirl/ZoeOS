from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json


class InheritedLineageBranchActionReceiptError(ValueError):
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


class InheritedLineageBranchActionReceipt:
    """
    Seal evidence that a real branch creation honored an inherited-lineage-aware
    next-step preparation.

    The branch must start at the exact selected verified parent. Current source
    provenance is always preserved. Inherited provenance, when present, must
    also survive the branch boundary unchanged.

    Evidence-only. This component creates no branch and mutates no repository.
    """

    ALLOWED_SOURCES = {"verified_candidate", "verified_merge_commit"}

    @staticmethod
    def _source_rank(source: str) -> int:
        return 1 if source == "verified_merge_commit" else 0

    @classmethod
    def _verify_preparation(cls, preparation):
        p = dict(preparation or {})
        reasons = []

        fp = str(p.get("inherited_lineage_next_step_fingerprint") or "")
        material = dict(p)
        material.pop("inherited_lineage_next_step_fingerprint", None)

        if p.get("schema_version") != 1:
            reasons.append("preparation_schema_version")
        if len(fp) != 64:
            reasons.append("inherited_lineage_next_step_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("inherited_lineage_next_step_fingerprint_mismatch")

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
                or p.get("selected_inherited_source_identity_preserved")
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

        return tuple(dict.fromkeys(reasons))

    def build(
        self,
        preparation,
        observation,
        *,
        component_version,
    ):
        prep = dict(preparation or {})
        obs = dict(observation or {})
        reasons = list(self._verify_preparation(prep))

        if not str(component_version or "").strip():
            reasons.append("component_version_required")
        if obs.get("action") != "create_branch":
            reasons.append("action_must_be_create_branch")
        if obs.get("success") is not True:
            reasons.append("success_required")

        branch = str(obs.get("branch_name") or "")
        base_sha = str(obs.get("base_sha") or "")
        initial_head_sha = str(obs.get("initial_head_sha") or "")

        if branch != str(prep.get("suggested_branch_name") or ""):
            reasons.append("observed_branch_name_mismatch")
        if base_sha != str(prep.get("selected_parent_sha") or ""):
            reasons.append("observed_base_sha_mismatch")
        if initial_head_sha != base_sha:
            reasons.append("initial_head_must_equal_base_sha")

        if str(obs.get("selected_source_kind") or "") != str(
            prep.get("selected_source_kind") or ""
        ):
            reasons.append("observed_source_kind_mismatch")
        if int(obs.get("selected_source_rank") or 0) != int(
            prep.get("selected_source_rank") or 0
        ):
            reasons.append("observed_source_rank_mismatch")

        inherited = bool(prep.get("selected_has_inherited_lineage"))
        if bool(obs.get("selected_has_inherited_lineage")) != inherited:
            reasons.append("observed_inherited_presence_mismatch")

        if inherited:
            if str(obs.get("selected_inherited_source_kind") or "") != str(
                prep.get("selected_inherited_source_kind") or ""
            ):
                reasons.append("observed_inherited_source_kind_mismatch")
            if int(obs.get("selected_inherited_source_rank") or 0) != int(
                prep.get("selected_inherited_source_rank") or 0
            ):
                reasons.append("observed_inherited_source_rank_mismatch")
            if (
                obs.get("selected_inherited_source_identity_preserved")
                is not True
            ):
                reasons.append(
                    "observed_inherited_identity_preservation_required"
                )

        if obs.get("files_modified") is not False:
            reasons.append(
                "branch_creation_observation_must_not_claim_file_modification"
            )
        if obs.get("commits_created") is not False:
            reasons.append(
                "branch_creation_observation_must_not_claim_commit_creation"
            )

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise InheritedLineageBranchActionReceiptError("|".join(reasons))

        receipt = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "inherited_lineage_branch_action_receipt",
            "inherited_lineage_next_step_fingerprint":
                prep["inherited_lineage_next_step_fingerprint"],
            "stable_parent_selection_fingerprint":
                prep["stable_parent_selection_fingerprint"],
            "selected_parent_sha": prep["selected_parent_sha"],
            "selected_source_kind": prep["selected_source_kind"],
            "selected_source_rank": int(prep["selected_source_rank"]),
            "selected_has_inherited_lineage": inherited,
            "selected_inherited_source_kind":
                prep.get("selected_inherited_source_kind"),
            "selected_inherited_source_rank":
                prep.get("selected_inherited_source_rank"),
            "selected_inherited_source_identity_preserved":
                prep.get("selected_inherited_source_identity_preserved"),
            "current_source_identity_preserved_through_branch": True,
            "inherited_source_identity_preserved_through_branch":
                True if inherited else None,
            "branch_name": branch,
            "base_sha": base_sha,
            "initial_head_sha": initial_head_sha,
            "action": "create_branch",
            "success": True,
            "branch_creation_observed": True,
            "branch_started_at_selected_verified_parent": True,
            "selection_revalidated_at_branch_boundary": True,
            "inherited_lineage_remained_integrity_only": True,
            "files_modified": False,
            "commits_created": False,
            "receipt_is_evidence_only": True,
            "repository_action_performed_by_component": False,
            "push_performed": False,
            "merge_performed": False,
            "promotion_performed": False,
        }
        receipt["branch_action_receipt_fingerprint"] = _sha256(
            _canonical(receipt)
        )
        return receipt

    @classmethod
    def verify(cls, receipt):
        r = dict(receipt or {})
        reasons = []

        fp = str(r.get("branch_action_receipt_fingerprint") or "")
        material = dict(r)
        material.pop("branch_action_receipt_fingerprint", None)

        if r.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("branch_action_receipt_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("branch_action_receipt_fingerprint_mismatch")

        if r.get("base_sha") != r.get("selected_parent_sha"):
            reasons.append("base_must_equal_selected_parent")
        if r.get("initial_head_sha") != r.get("base_sha"):
            reasons.append("initial_head_must_equal_base")

        source = str(r.get("selected_source_kind") or "")
        rank = int(r.get("selected_source_rank") or 0)
        if source not in cls.ALLOWED_SOURCES:
            reasons.append("selected_source_kind_invalid")
        elif rank != cls._source_rank(source):
            reasons.append("selected_source_rank_mismatch")

        inherited = r.get("selected_has_inherited_lineage")
        if inherited is True:
            inherited_source = str(
                r.get("selected_inherited_source_kind") or ""
            )
            inherited_rank = int(
                r.get("selected_inherited_source_rank") or 0
            )
            if inherited_source not in cls.ALLOWED_SOURCES:
                reasons.append("selected_inherited_source_kind_invalid")
            elif inherited_rank != cls._source_rank(inherited_source):
                reasons.append("selected_inherited_source_rank_mismatch")
            if (
                r.get(
                    "selected_inherited_source_identity_preserved"
                )
                is not True
            ):
                reasons.append(
                    "selected_inherited_identity_preservation_required"
                )
            if (
                r.get(
                    "inherited_source_identity_preserved_through_branch"
                )
                is not True
            ):
                reasons.append(
                    "inherited_source_identity_preserved_through_branch_required"
                )
        elif inherited is False:
            if (
                r.get("selected_inherited_source_kind") is not None
                or r.get("selected_inherited_source_rank") is not None
                or r.get(
                    "selected_inherited_source_identity_preserved"
                )
                is not None
                or r.get(
                    "inherited_source_identity_preserved_through_branch"
                )
                is not None
            ):
                reasons.append(
                    "non_inherited_receipt_must_not_claim_inherited_fields"
                )
        else:
            reasons.append("selected_has_inherited_lineage_required")

        for key in (
            "current_source_identity_preserved_through_branch",
            "branch_creation_observed",
            "branch_started_at_selected_verified_parent",
            "selection_revalidated_at_branch_boundary",
            "inherited_lineage_remained_integrity_only",
            "receipt_is_evidence_only",
        ):
            if r.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "files_modified",
            "commits_created",
            "repository_action_performed_by_component",
            "push_performed",
            "merge_performed",
            "promotion_performed",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
