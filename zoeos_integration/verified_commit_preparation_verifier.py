from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json
import subprocess


class VerifiedCommitPreparationVerifierError(ValueError):
    pass


@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self):
        return asdict(self)


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sha256(value):
    return hashlib.sha256(value).hexdigest()


class VerifiedCommitPreparationVerifier:
    """Verify a staged ZoeOS evolution step and emit local-only commit authorization."""

    @staticmethod
    def _verify_staging_receipt(receipt):
        r = dict(receipt or {})
        reasons = []
        fp = str(r.get("verified_staging_fingerprint") or "")
        material = dict(r)
        material.pop("verified_staging_fingerprint", None)
        if r.get("schema_version") != 1:
            reasons.append("staging_receipt_schema_version")
        if len(fp) != 64:
            reasons.append("verified_staging_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("verified_staging_fingerprint_mismatch")
        paths = list(r.get("staged_paths") or [])
        hashes = dict(r.get("staged_hashes") or {})
        if int(r.get("staged_file_count") or 0) != len(paths):
            reasons.append("staged_file_count_mismatch")
        if not paths:
            reasons.append("staged_paths_required")
        if set(paths) != set(hashes):
            reasons.append("staged_hash_map_mismatch")
        if not r.get("required_tests"):
            reasons.append("required_tests_missing")
        if not str(r.get("rollback_plan") or "").strip():
            reasons.append("rollback_plan_missing")
        for key in (
            "index_clean_before_staging_verified",
            "tracked_working_tree_clean_before_staging_verified",
            "untracked_path_set_reverified",
            "authorized_hashes_reverified",
            "exact_path_set_staged",
            "staged_blob_hashes_verified",
            "no_unexpected_untracked_after_staging",
            "staging_performed",
            "commit_preparation_permitted_next",
            "repository_action_performed",
        ):
            if r.get(key) is not True:
                reasons.append(key + "_required")
        for key in ("network_action_performed", "project_command_executed", "commit_created", "push_performed"):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _git(repo: Path, *args: str, binary: bool = False):
        p = subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=not binary, check=False)
        if p.returncode != 0:
            err = p.stderr.decode(errors="replace") if binary else p.stderr
            raise VerifiedCommitPreparationVerifierError("git_command_failed:" + " ".join(args) + ":" + err.strip())
        return p.stdout

    @classmethod
    def _staged_state(cls, repo: Path):
        paths = [
            line.strip()
            for line in cls._git(repo, "diff", "--cached", "--name-only", "--diff-filter=A").splitlines()
            if line.strip()
        ]
        hashes = {}
        for path in paths:
            blob = cls._git(repo, "show", f":{path}", binary=True)
            hashes[path] = _sha256(blob)
        return sorted(paths), hashes

    def verify(self, staging_receipt, repository, *, component_version):
        r = dict(staging_receipt or {})
        reasons = list(self._verify_staging_receipt(r))
        repo = Path(repository).expanduser().resolve()
        if not repo.is_dir():
            reasons.append("repository_directory_required")
        if not (repo / ".git").exists():
            reasons.append("git_repository_required")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")
        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise VerifiedCommitPreparationVerifierError("|".join(reasons))

        expected_paths = sorted(r["staged_paths"])
        expected_hashes = dict(r["staged_hashes"])
        staged_paths, staged_hashes = self._staged_state(repo)
        if staged_paths != expected_paths:
            raise VerifiedCommitPreparationVerifierError("staged_path_set_mismatch")
        if staged_hashes != expected_hashes:
            raise VerifiedCommitPreparationVerifierError("staged_blob_hash_mismatch")
        if self._git(repo, "diff", "--name-only").strip():
            raise VerifiedCommitPreparationVerifierError("unstaged_tracked_drift_rejected")
        if self._git(repo, "ls-files", "--others", "--exclude-standard").strip():
            raise VerifiedCommitPreparationVerifierError("unexpected_untracked_files_rejected")

        auth = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "zoeos_verified_commit_preparation_authorization",
            "source_verified_staging_fingerprint": r["verified_staging_fingerprint"],
            "candidate_id": str(r["candidate_id"]),
            "exact_staged_file_count": len(staged_paths),
            "exact_staged_paths": staged_paths,
            "exact_staged_hashes": staged_hashes,
            "staged_path_set_reverified": True,
            "staged_blob_hashes_reverified": True,
            "unstaged_tracked_tree_clean_verified": True,
            "no_unexpected_untracked_files_verified": True,
            "required_tests": list(r["required_tests"]),
            "rollback_plan": str(r["rollback_plan"]),
            "commit_scope": "local_only",
            "local_commit_authorized_next": True,
            "authorization_only": True,
            "network_action_performed": False,
            "repository_action_performed": False,
            "project_command_executed": False,
            "commit_created": False,
            "push_performed": False,
        }
        auth["commit_preparation_fingerprint"] = _sha256(_canonical(auth))
        return auth

    @staticmethod
    def verify_authorization(auth):
        a = dict(auth or {})
        reasons = []
        fp = str(a.get("commit_preparation_fingerprint") or "")
        material = dict(a)
        material.pop("commit_preparation_fingerprint", None)
        if a.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("commit_preparation_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("commit_preparation_fingerprint_mismatch")
        paths = list(a.get("exact_staged_paths") or [])
        hashes = dict(a.get("exact_staged_hashes") or {})
        if int(a.get("exact_staged_file_count") or 0) != len(paths):
            reasons.append("exact_staged_file_count_mismatch")
        if set(paths) != set(hashes):
            reasons.append("exact_staged_hash_map_mismatch")
        if a.get("commit_scope") != "local_only":
            reasons.append("commit_scope_must_be_local_only")
        for key in (
            "staged_path_set_reverified",
            "staged_blob_hashes_reverified",
            "unstaged_tracked_tree_clean_verified",
            "no_unexpected_untracked_files_verified",
            "local_commit_authorized_next",
            "authorization_only",
        ):
            if a.get(key) is not True:
                reasons.append(key + "_required")
        for key in ("network_action_performed", "repository_action_performed", "project_command_executed", "commit_created", "push_performed"):
            if a.get(key) is not False:
                reasons.append(key + "_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
