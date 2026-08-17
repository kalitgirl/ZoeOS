from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json
import subprocess

class ExactSetStagingExecutorError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

class ExactSetStagingExecutor:
    """
    Stage exactly the added files authorized by an execution-bound commit
    preparation, then verify the Git index contains exactly that set and that
    every staged blob hash matches the observed SHA-256 recorded by the prep.

    The executor never creates a commit, pushes, merges, releases, or promotes.
    It invokes only fixed git subcommands with argument arrays, never a shell.
    """

    def __init__(self, *, git_binary="git"):
        self.git_binary = str(git_binary)

    @staticmethod
    def verify_preparation(prep):
        p = dict(prep or {})
        reasons = []
        fp = str(p.get("commit_preparation_fingerprint") or "")
        material = dict(p)
        material.pop("commit_preparation_fingerprint", None)

        if p.get("schema_version") != 1:
            reasons.append("preparation_schema_version")
        if len(fp) != 64:
            reasons.append("commit_preparation_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("commit_preparation_fingerprint_mismatch")

        changes = list(p.get("observed_changes") or [])
        if int(p.get("observed_change_count") or 0) != len(changes):
            reasons.append("observed_change_count_mismatch")
        if not changes:
            reasons.append("observed_changes_required")

        seen = set()
        for row in changes:
            path = str(row.get("path") or "")
            if row.get("status") != "added":
                reasons.append("only_added_changes_allowed")
            if not (path.startswith("zoeos_integration/") or path.startswith("tests/")):
                reasons.append("unsafe_observed_path")
            if ".." in path.split("/"):
                reasons.append("path_traversal_forbidden")
            if path in seen:
                reasons.append("duplicate_observed_path")
            seen.add(path)
            hs = str(row.get("sha256") or "").lower()
            if len(hs) != 64 or any(ch not in "0123456789abcdef" for ch in hs):
                reasons.append("observed_sha256_required")

        for key in (
            "changed_files_exactly_match_execution_receipt",
            "changed_hashes_exactly_match_execution_receipt",
            "added_only",
            "staging_permitted_next",
            "preparation_only",
        ):
            if p.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "staging_performed",
            "commit_created",
            "repository_action_performed",
            "push_performed",
            "merge_performed",
            "promotion_performed",
        ):
            if p.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))

    def _git(self, root: Path, *args: str) -> str:
        result = subprocess.run(
            [self.git_binary, "-C", str(root), *args],
            check=False,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise ExactSetStagingExecutorError(
                "git_command_failed:" + " ".join(args) + ":" + result.stderr.strip()
            )
        return result.stdout

    def execute(self, preparation, workspace, *, component_version):
        prep = dict(preparation or {})
        reasons = list(self.verify_preparation(prep).reasons)
        if not str(component_version or "").strip():
            reasons.append("component_version_required")
        root = Path(workspace).expanduser().resolve()
        if not root.is_dir():
            reasons.append("workspace_must_be_directory")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise ExactSetStagingExecutorError("|".join(reasons))

        if self._git(root, "rev-parse", "--is-inside-work-tree").strip() != "true":
            raise ExactSetStagingExecutorError("workspace_must_be_git_repository")
        if self._git(root, "diff", "--cached", "--name-only").strip():
            raise ExactSetStagingExecutorError("index_must_be_clean_before_staging")

        changes = sorted(prep["observed_changes"], key=lambda x: x["path"])
        expected = {row["path"]: row["sha256"].lower() for row in changes}

        for path, expected_sha in expected.items():
            target = (root / path).resolve()
            try:
                target.relative_to(root)
            except ValueError as exc:
                raise ExactSetStagingExecutorError("target_escapes_workspace") from exc
            if not target.is_file():
                raise ExactSetStagingExecutorError("authorized_file_missing")
            if _sha256(target.read_bytes()) != expected_sha:
                raise ExactSetStagingExecutorError("working_tree_hash_mismatch")

        self._git(root, "add", "--", *expected.keys())

        staged = [
            line.strip()
            for line in self._git(root, "diff", "--cached", "--name-only", "--diff-filter=A").splitlines()
            if line.strip()
        ]
        if set(staged) != set(expected):
            self._git(root, "reset", "--", *expected.keys())
            raise ExactSetStagingExecutorError("staged_path_set_mismatch")

        staged_hashes = {}
        for path in sorted(staged):
            staged_bytes = subprocess.run(
                [self.git_binary, "-C", str(root), "show", f":{path}"],
                check=False,
                capture_output=True,
            )
            if staged_bytes.returncode != 0:
                self._git(root, "reset", "--", *expected.keys())
                raise ExactSetStagingExecutorError("staged_blob_read_failed")
            actual = _sha256(staged_bytes.stdout)
            if actual != expected[path]:
                self._git(root, "reset", "--", *expected.keys())
                raise ExactSetStagingExecutorError("staged_hash_mismatch")
            staged_hashes[path] = actual

        receipt = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "exact_set_staging_execution_receipt",
            "commit_preparation_fingerprint": prep["commit_preparation_fingerprint"],
            "file_write_execution_fingerprint": prep["file_write_execution_fingerprint"],
            "branch_name": prep["branch_name"],
            "selected_parent_sha": prep["selected_parent_sha"],
            "staged_count": len(staged),
            "staged_paths": sorted(staged),
            "staged_hashes": staged_hashes,
            "working_tree_hashes_reverified_before_staging": True,
            "staged_path_set_exactly_matches_preparation": True,
            "staged_hashes_exactly_match_preparation": True,
            "staging_performed": True,
            "commit_created": False,
            "repository_action_scope": "local_index_only",
            "push_performed": False,
            "merge_performed": False,
            "promotion_performed": False,
        }
        receipt["staging_execution_fingerprint"] = _sha256(_canonical(receipt))
        return receipt

    @staticmethod
    def verify_receipt(receipt):
        r = dict(receipt or {})
        reasons = []
        fp = str(r.get("staging_execution_fingerprint") or "")
        material = dict(r)
        material.pop("staging_execution_fingerprint", None)

        if r.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("staging_execution_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("staging_execution_fingerprint_mismatch")

        paths = list(r.get("staged_paths") or [])
        hashes = dict(r.get("staged_hashes") or {})
        if int(r.get("staged_count") or 0) != len(paths):
            reasons.append("staged_count_mismatch")
        if set(paths) != set(hashes):
            reasons.append("staged_hash_map_mismatch")
        for hs in hashes.values():
            if len(str(hs or "")) != 64:
                reasons.append("staged_hash_required")

        for key in (
            "working_tree_hashes_reverified_before_staging",
            "staged_path_set_exactly_matches_preparation",
            "staged_hashes_exactly_match_preparation",
            "staging_performed",
        ):
            if r.get(key) is not True:
                reasons.append(key + "_required")

        if r.get("repository_action_scope") != "local_index_only":
            reasons.append("repository_action_scope_mismatch")
        for key in ("commit_created", "push_performed", "merge_performed", "promotion_performed"):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
