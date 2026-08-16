from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json

from .repository_action_receipt import RepositoryActionReceipt

class ReceiptBoundBranchStatePreflightError(ValueError):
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

class ReceiptBoundBranchStatePreflight:
    """
    Compare one exact sealed v1.21.4 branch-creation receipt with a
    caller-supplied current branch observation.

    This is inspection only. It does not query GitHub itself, execute commands,
    modify files, move refs, commit, stage, push, merge, release, or promote.
    """

    def build(
        self,
        repository_action_receipt,
        branch_observation,
        *,
        component_version,
    ):
        receipt = dict(repository_action_receipt or {})
        obs = dict(branch_observation or {})
        reasons = list(RepositoryActionReceipt.verify(receipt).reasons)

        expected_branch = str(receipt.get("branch_name") or "")
        expected_head = str(receipt.get("head_sha") or "")
        observed_branch = str(obs.get("branch_name") or "").strip()
        observed_head = str(obs.get("head_sha") or "").strip()

        if not str(component_version or "").strip():
            reasons.append("component_version_required")
        if observed_branch != expected_branch:
            reasons.append("observed_branch_name_mismatch")
        if observed_head != expected_head:
            reasons.append("observed_branch_head_drift")
        if len(observed_head) != 40:
            reasons.append("observed_head_sha_required")

        if obs.get("observation_only") is not True:
            reasons.append("observation_only_required")
        if obs.get("commands_executed_by_component") is not False:
            reasons.append("commands_executed_by_component_must_be_false")
        if obs.get("files_modified_by_component") is not False:
            reasons.append("files_modified_by_component_must_be_false")
        if obs.get("repository_writes_by_component") is not False:
            reasons.append("repository_writes_by_component_must_be_false")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise ReceiptBoundBranchStatePreflightError("|".join(reasons))

        identity = {
            "repository_action_receipt_fingerprint":
                receipt["repository_action_receipt_fingerprint"],
            "branch_name": observed_branch,
            "head_sha": observed_head,
        }

        preflight = {
            "schema_version": 1,
            "component_version": str(component_version),
            "source": "repository_action_receipt",
            "repository_action_receipt_fingerprint":
                receipt["repository_action_receipt_fingerprint"],
            "next_step_preparation_fingerprint":
                receipt["next_step_preparation_fingerprint"],
            "baseline_selection_fingerprint":
                receipt["baseline_selection_fingerprint"],
            "branch_name": observed_branch,
            "expected_head_sha": expected_head,
            "observed_head_sha": observed_head,
            "branch_head_unchanged_since_creation": True,
            "branch_state_clean_for_separate_write_review": True,
            "preflight_kind": "receipt_bound_branch_state_preflight",
            "preflight_only": True,
            "observation_only": True,
            "dedupe_key": _sha256(_canonical(identity)),
            "requires_separate_write_review": True,
            "commands_executed_by_component": False,
            "files_modified_by_component": False,
            "repository_writes_by_component": False,
            "execution_authority": False,
            "file_modification_authority": False,
            "branch_update_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
            "claims_files_modified": False,
            "claims_commits_created": False,
            "claims_branch_moved": False,
        }
        preflight["branch_state_preflight_fingerprint"] = _sha256(
            _canonical(preflight)
        )
        return preflight

    @staticmethod
    def verify(preflight):
        p = dict(preflight or {})
        reasons = []

        fp = str(p.get("branch_state_preflight_fingerprint") or "")
        material = dict(p)
        material.pop("branch_state_preflight_fingerprint", None)

        if p.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("branch_state_preflight_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("branch_state_preflight_fingerprint_mismatch")

        for key in (
            "repository_action_receipt_fingerprint",
            "next_step_preparation_fingerprint",
            "baseline_selection_fingerprint",
            "dedupe_key",
        ):
            if len(str(p.get(key) or "")) != 64:
                reasons.append(key + "_required")

        expected = str(p.get("expected_head_sha") or "")
        observed = str(p.get("observed_head_sha") or "")
        if len(expected) != 40:
            reasons.append("expected_head_sha_required")
        if observed != expected:
            reasons.append("observed_branch_head_drift")

        if p.get("branch_head_unchanged_since_creation") is not True:
            reasons.append("branch_head_unchanged_claim_required")
        if p.get("branch_state_clean_for_separate_write_review") is not True:
            reasons.append("clean_state_claim_required")
        if p.get("preflight_only") is not True:
            reasons.append("preflight_only_required")
        if p.get("observation_only") is not True:
            reasons.append("observation_only_required")
        if p.get("requires_separate_write_review") is not True:
            reasons.append("separate_write_review_required")

        identity = {
            "repository_action_receipt_fingerprint":
                p.get("repository_action_receipt_fingerprint"),
            "branch_name": p.get("branch_name"),
            "head_sha": observed,
        }
        if len(str(p.get("dedupe_key") or "")) == 64:
            if _sha256(_canonical(identity)) != p["dedupe_key"]:
                reasons.append("dedupe_key_mismatch")

        for key in (
            "commands_executed_by_component",
            "files_modified_by_component",
            "repository_writes_by_component",
            "execution_authority",
            "file_modification_authority",
            "branch_update_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
            "claims_files_modified",
            "claims_commits_created",
            "claims_branch_moved",
        ):
            if p.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
