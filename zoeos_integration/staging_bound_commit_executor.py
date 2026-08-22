from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json
import subprocess

class StagingBoundCommitExecutorError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class StagingBoundCommitExecutor:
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
            raise StagingBoundCommitExecutorError(
                "git_command_failed:" + " ".join(args) + ":" + proc.stderr.strip()
            )
        return proc.stdout

    @staticmethod
    def _verify_staging_receipt(r):
        r = dict(r or {})
        reasons = []
        fp = str(r.get("staging_execution_fingerprint") or "")
        material = dict(r)
        material.pop("staging_execution_fingerprint", None)

        if r.get("schema_version") != 1:
            reasons.append("staging_receipt_schema_version")
        if len(fp) != 64:
            reasons.append("staging_execution_fingerprint_missing")
        elif _sha(_canonical(material)) != fp:
            reasons.append("staging_execution_fingerprint_mismatch")

        paths = list(r.get("staged_paths") or [])
        hashes = dict(r.get("staged_hashes") or {})
        if int(r.get("staged_count") or 0) != len(paths):
            reasons.append("staged_count_mismatch")
        if set(paths) != set(hashes):
            reasons.append("staged_hash_map_mismatch")

        for path in paths:
            hs = str(hashes.get(path) or "")
            if len(hs) != 64:
                reasons.append("staged_hash_required")

        for key in (
            "index_was_clean_before_staging",
            "working_tree_hashes_verified_before_staging",
            "exact_path_set_staged",
            "staged_blob_hashes_verified",
        ):
            if r.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "commit_created",
            "push_performed",
            "merge_performed",
            "promotion_performed",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _index_snapshot(repo: Path):
        out = StagingBoundCommitExecutor._run(
            repo, "diff", "--cached", "--name-only", "--diff-filter=ACMRTUXB"
        )
        paths = [line.strip() for line in out.splitlines() if line.strip()]
        hashes = {}
        for path in paths:
            proc = subprocess.run(
                ["git", "show", f":{path}"],
                cwd=str(repo),
                capture_output=True,
                check=False,
            )
            if proc.returncode != 0:
                raise StagingBoundCommitExecutorError(
                    "git_command_failed:show:" + proc.stderr.decode(errors="replace").strip()
                )
            hashes[path] = _sha(proc.stdout)
        return paths, hashes

    def execute(self, staging_receipt, repository, *, commit_message, component_version):
        receipt = dict(staging_receipt or {})
        reasons = list(self._verify_staging_receipt(receipt))

        repo = Path(repository).expanduser().resolve()
        message = str(commit_message or "").strip()
        if not repo.is_dir():
            reasons.append("repository_directory_required")
        if not (repo / ".git").exists():
            reasons.append("git_repository_required")
        if not message:
            reasons.append("commit_message_required")
        if len(message) > 120:
            reasons.append("commit_message_too_long")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise StagingBoundCommitExecutorError("|".join(reasons))

        expected_paths = sorted(receipt["staged_paths"])
        expected_hashes = dict(receipt["staged_hashes"])

        observed_paths, observed_hashes = self._index_snapshot(repo)
        observed_paths = sorted(observed_paths)

        if observed_paths != expected_paths:
            raise StagingBoundCommitExecutorError("staged_path_set_mismatch")
        if observed_hashes != expected_hashes:
            raise StagingBoundCommitExecutorError("staged_blob_hash_mismatch")

        before = self._run(repo, "rev-parse", "HEAD").strip()

        self._run(
            repo,
            "-c", "user.name=ZoeOS Automation",
            "-c", "user.email=zoeos@local.invalid",
            "commit",
            "-m", message,
            "--no-gpg-sign",
        )

        after = self._run(repo, "rev-parse", "HEAD").strip()
        if after == before:
            raise StagingBoundCommitExecutorError("commit_head_did_not_advance")

        committed_paths = [
            line.strip()
            for line in self._run(
                repo, "diff-tree", "--no-commit-id", "--name-only", "-r", after
            ).splitlines()
            if line.strip()
        ]
        if sorted(committed_paths) != expected_paths:
            raise StagingBoundCommitExecutorError("committed_path_set_mismatch")

        remaining = self._run(repo, "diff", "--cached", "--name-only").strip()
        if remaining:
            raise StagingBoundCommitExecutorError("index_not_clean_after_commit")

        out = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "staging_bound_commit_execution_receipt",
            "staging_execution_fingerprint": receipt["staging_execution_fingerprint"],
            "commit_preparation_fingerprint": receipt["commit_preparation_fingerprint"],
            "branch_name": receipt["branch_name"],
            "parent_commit_sha": before,
            "commit_sha": after,
            "commit_message": message,
            "committed_paths": expected_paths,
            "committed_hashes": expected_hashes,
            "exact_staged_set_reverified_before_commit": True,
            "exact_staged_hashes_reverified_before_commit": True,
            "exact_committed_path_set_verified": True,
            "index_clean_after_commit": True,
            "commit_created": True,
            "push_performed": False,
            "merge_performed": False,
            "promotion_performed": False,
            "remote_mutation_performed": False,
        }
        out["commit_execution_fingerprint"] = _sha(_canonical(out))
        return out

    @staticmethod
    def verify_receipt(r):
        r = dict(r or {})
        reasons = []
        fp = str(r.get("commit_execution_fingerprint") or "")
        material = dict(r)
        material.pop("commit_execution_fingerprint", None)

        if r.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("commit_execution_fingerprint_missing")
        elif _sha(_canonical(material)) != fp:
            reasons.append("commit_execution_fingerprint_mismatch")

        if len(str(r.get("parent_commit_sha") or "")) != 40:
            reasons.append("parent_commit_sha_required")
        if len(str(r.get("commit_sha") or "")) != 40:
            reasons.append("commit_sha_required")
        if r.get("parent_commit_sha") == r.get("commit_sha"):
            reasons.append("commit_must_advance_head")

        for key in (
            "exact_staged_set_reverified_before_commit",
            "exact_staged_hashes_reverified_before_commit",
            "exact_committed_path_set_verified",
            "index_clean_after_commit",
            "commit_created",
        ):
            if r.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "push_performed",
            "merge_performed",
            "promotion_performed",
            "remote_mutation_performed",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
