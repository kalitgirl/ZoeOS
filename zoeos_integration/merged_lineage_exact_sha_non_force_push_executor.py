from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json
import subprocess


class MergedLineageExactShaNonForcePushExecutorError(ValueError):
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


class MergedLineageExactShaNonForcePushExecutor:
    """
    Push exactly one repository-validated commit SHA to exactly one branch on
    origin, without force, while preserving stable-parent source kind/rank.

    Before push:
    - push-preparation fingerprint must verify;
    - local HEAD and branch must match the prepared validated commit;
    - remote branch must still be an ancestor of the validated commit.

    After push:
    - remote branch must resolve to exactly the validated commit SHA;
    - selected source kind/rank are sealed into the execution receipt.

    No merge, release, branch deletion, force-ref update, or promotion occurs.
    """

    @staticmethod
    def _run(repo: Path, *args: str) -> str:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(repo),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise MergedLineageExactShaNonForcePushExecutorError(
                "git_command_failed:" + " ".join(args) + ":" + proc.stderr.strip()
            )
        return proc.stdout

    @staticmethod
    def _verify_preparation(prep):
        p = dict(prep or {})
        reasons = []

        fp = str(p.get("push_preparation_fingerprint") or "")
        material = dict(p)
        material.pop("push_preparation_fingerprint", None)

        if p.get("schema_version") != 1:
            reasons.append("push_preparation_schema_version")
        if len(fp) != 64:
            reasons.append("push_preparation_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("push_preparation_fingerprint_mismatch")

        if p.get("validation_candidate_sha") != p.get("commit_sha"):
            reasons.append("validation_candidate_sha_mismatch")
        if p.get("validation_status") != "completed":
            reasons.append("validation_status_must_be_completed")
        if p.get("validation_conclusion") != "success":
            reasons.append("validation_conclusion_must_be_success")
        if p.get("remote_name") != "origin":
            reasons.append("remote_name_must_be_origin")
        if p.get("target_branch") != p.get("branch_name"):
            reasons.append("target_branch_must_match_commit_branch")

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
            "selection_source_identity_preserved_through_push_preparation",
            "exact_commit_validation_verified",
            "push_permitted_next",
            "push_requires_exact_commit_sha",
            "push_requires_no_force",
            "preparation_only",
        ):
            if p.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "repository_action_performed",
            "push_performed",
            "merge_performed",
            "promotion_performed",
        ):
            if p.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return tuple(dict.fromkeys(reasons))

    def execute(self, preparation, repository, *, component_version):
        prep = dict(preparation or {})
        reasons = list(self._verify_preparation(prep))
        repo = Path(repository).expanduser().resolve()

        if not repo.is_dir():
            reasons.append("repository_directory_required")
        if not (repo / ".git").exists():
            reasons.append("git_repository_required")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise MergedLineageExactShaNonForcePushExecutorError("|".join(reasons))

        expected = str(prep["commit_sha"])
        branch = str(prep["target_branch"])

        local_head = self._run(repo, "rev-parse", "HEAD").strip()
        if local_head != expected:
            raise MergedLineageExactShaNonForcePushExecutorError(
                "local_head_mismatch"
            )

        local_branch = self._run(repo, "branch", "--show-current").strip()
        if local_branch != branch:
            raise MergedLineageExactShaNonForcePushExecutorError(
                "local_branch_mismatch"
            )

        self._run(repo, "fetch", "--no-tags", "origin", branch)
        remote_before = self._run(repo, "rev-parse", "FETCH_HEAD").strip()

        ancestor = subprocess.run(
            ["git", "merge-base", "--is-ancestor", remote_before, expected],
            cwd=str(repo),
            capture_output=True,
            text=True,
            check=False,
        )
        if ancestor.returncode != 0:
            raise MergedLineageExactShaNonForcePushExecutorError(
                "remote_branch_advanced_or_diverged"
            )

        self._run(
            repo,
            "push",
            "--porcelain",
            "origin",
            f"{expected}:refs/heads/{branch}",
        )

        remote_after = self._run(
            repo,
            "ls-remote",
            "--heads",
            "origin",
            f"refs/heads/{branch}",
        ).strip()
        if not remote_after:
            raise MergedLineageExactShaNonForcePushExecutorError(
                "remote_branch_missing_after_push"
            )
        remote_after_sha = remote_after.split()[0]
        if remote_after_sha != expected:
            raise MergedLineageExactShaNonForcePushExecutorError(
                "remote_head_mismatch_after_push"
            )

        receipt = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind":
                "merged_lineage_exact_sha_non_force_push_execution_receipt",
            "push_preparation_fingerprint":
                prep["push_preparation_fingerprint"],
            "validated_commit_sha": expected,
            "remote_name": "origin",
            "target_branch": branch,
            "selected_parent_sha": prep["selected_parent_sha"],
            "selected_source_kind": prep["selected_source_kind"],
            "selected_source_rank": int(prep["selected_source_rank"]),
            "merged_lineage_choice_preserved":
                prep["merged_lineage_choice_preserved"],
            "selection_source_identity_preserved_through_push": True,
            "remote_head_before_push": remote_before,
            "remote_head_after_push": remote_after_sha,
            "local_head_reverified": True,
            "local_branch_reverified": True,
            "remote_head_reverified_before_push": True,
            "non_force_ancestry_check_passed": True,
            "exact_validated_sha_pushed": True,
            "remote_head_verified_after_push": True,
            "push_performed": True,
            "force_push_performed": False,
            "merge_performed": False,
            "promotion_performed": False,
            "release_performed": False,
            "branch_deleted": False,
        }
        receipt["push_execution_fingerprint"] = _sha256(
            _canonical(receipt)
        )
        return receipt

    @staticmethod
    def verify_receipt(receipt):
        r = dict(receipt or {})
        reasons = []

        fp = str(r.get("push_execution_fingerprint") or "")
        material = dict(r)
        material.pop("push_execution_fingerprint", None)

        if r.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("push_execution_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("push_execution_fingerprint_mismatch")

        if r.get("remote_head_after_push") != r.get("validated_commit_sha"):
            reasons.append("remote_head_must_equal_validated_commit")

        source = str(r.get("selected_source_kind") or "")
        rank = int(r.get("selected_source_rank") or 0)
        if source == "verified_merge_commit":
            if rank != 1:
                reasons.append("verified_merge_source_rank_must_be_one")
            if r.get("merged_lineage_choice_preserved") is not True:
                reasons.append("merged_lineage_choice_must_be_preserved")
        elif source == "verified_candidate":
            if rank != 0:
                reasons.append("verified_candidate_source_rank_must_be_zero")
        else:
            reasons.append("selected_source_kind_invalid")

        for key in (
            "selection_source_identity_preserved_through_push",
            "local_head_reverified",
            "local_branch_reverified",
            "remote_head_reverified_before_push",
            "non_force_ancestry_check_passed",
            "exact_validated_sha_pushed",
            "remote_head_verified_after_push",
            "push_performed",
        ):
            if r.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "force_push_performed",
            "merge_performed",
            "promotion_performed",
            "release_performed",
            "branch_deleted",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
