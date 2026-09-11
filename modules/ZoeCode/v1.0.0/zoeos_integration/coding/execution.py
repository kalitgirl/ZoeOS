"""Approval-bound staging and application for ZoeCode proposals.

The local model never receives write or process authority.  A trusted host may
issue a short-lived approval for one exact preview, validate it in a disposable
staging copy, and then commit only the hash-bound text files named by that
preview.  Deletes, renames, shell strings, network claims, and path expansion
remain unsupported.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
import hashlib
import hmac
import json
import os
import secrets
import shutil
import stat
import subprocess
import tempfile
import time

from .diffing import sha256_text
from .errors import CodingPreviewError
from .policy import CodingRuntimePolicy
from .repository import ReadOnlyRepository, validate_generated_text


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


@dataclass(frozen=True)
class CodingExecutionPolicy:
    approval_ttl_seconds: int = 600
    max_staging_files: int = 5_000
    max_staging_bytes: int = 100_000_000
    max_test_output_chars: int = 20_000

    def __post_init__(self) -> None:
        if not 30 <= self.approval_ttl_seconds <= 3_600:
            raise CodingPreviewError("invalid_approval_ttl")
        if not 1 <= self.max_staging_files <= 20_000:
            raise CodingPreviewError("invalid_max_staging_files")
        if not 1_000_000 <= self.max_staging_bytes <= 500_000_000:
            raise CodingPreviewError("invalid_max_staging_bytes")
        if not 1_000 <= self.max_test_output_chars <= 100_000:
            raise CodingPreviewError("invalid_max_test_output_chars")


def _validate_test_registry(raw: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    if not isinstance(raw, Mapping) or raw.get("execution_enabled") is not True:
        raise CodingPreviewError("execution_test_registry_not_enabled")
    source = raw.get("tests")
    if not isinstance(source, Mapping):
        raise CodingPreviewError("execution_tests_must_be_object")
    tests: dict[str, dict[str, Any]] = {}
    for test_id, entry in source.items():
        if not isinstance(test_id, str) or not test_id or len(test_id) > 80:
            raise CodingPreviewError("invalid_execution_test_id")
        if not isinstance(entry, Mapping) or set(entry) != {
            "description", "argv", "timeout_seconds", "working_directory"
        }:
            raise CodingPreviewError("invalid_execution_test_entry:" + test_id)
        argv = entry.get("argv")
        timeout = entry.get("timeout_seconds")
        if (
            not isinstance(argv, list) or not argv or len(argv) > 16
            or not all(isinstance(part, str) and part and len(part) <= 256 for part in argv)
        ):
            raise CodingPreviewError("invalid_execution_test_argv:" + test_id)
        if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= 600:
            raise CodingPreviewError("invalid_execution_test_timeout:" + test_id)
        if entry.get("working_directory") != ".":
            raise CodingPreviewError("execution_test_directory_must_be_root:" + test_id)
        description = entry.get("description")
        if not isinstance(description, str) or not description.strip() or len(description) > 300:
            raise CodingPreviewError("invalid_execution_test_description:" + test_id)
        tests[test_id] = {
            "description": description.strip(),
            "argv": list(argv),
            "timeout_seconds": timeout,
            "working_directory": ".",
        }
    return tests


class ApprovedCodingExecutor:
    """Apply one exact, explicitly approved preview after staged validation."""

    component_version = "1.0.0"

    def __init__(
        self,
        repository_root: str | os.PathLike[str],
        approval_key: bytes,
        trusted_tests: Mapping[str, Any],
        *,
        runtime_policy: CodingRuntimePolicy | None = None,
        execution_policy: CodingExecutionPolicy | None = None,
    ) -> None:
        if not isinstance(approval_key, bytes) or len(approval_key) < 32:
            raise CodingPreviewError("approval_key_must_be_at_least_32_bytes")
        self._approval_key = approval_key
        self._runtime_policy = CodingRuntimePolicy.constrain(runtime_policy or CodingRuntimePolicy())
        self._execution_policy = execution_policy or CodingExecutionPolicy()
        self._repository = ReadOnlyRepository(repository_root, self._runtime_policy)
        self._tests = _validate_test_registry(trusted_tests)
        self._consumed: set[str] = set()

    def health(self) -> dict[str, Any]:
        return {
            "ok": True,
            "component": "zoecode_approved_executor",
            "component_version": self.component_version,
            "mode": "explicit_approval_only",
            "api_keys_required": False,
            "external_network_access": False,
            "model_write_authority": False,
            "model_process_authority": False,
            "deletes_supported": False,
            "renames_supported": False,
            "staged_validation": True,
            "rollback_on_commit_failure": True,
            "trusted_test_ids": sorted(self._tests),
        }

    def _approved_material(self, preview: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(preview, Mapping):
            raise CodingPreviewError("preview_must_be_object")
        if preview.get("mode") != "preview_only" or preview.get("proposal_only") is not True:
            raise CodingPreviewError("approved_input_must_be_preview")
        request_id = preview.get("request_id")
        context = preview.get("context_manifest")
        edits = preview.get("proposed_edits")
        tests = preview.get("test_preview")
        if not isinstance(request_id, str) or not request_id.startswith("zoecode_"):
            raise CodingPreviewError("invalid_preview_request_id")
        if not isinstance(context, Mapping) or not isinstance(context.get("fingerprint"), str):
            raise CodingPreviewError("invalid_preview_context")
        if not isinstance(edits, list) or not edits:
            raise CodingPreviewError("preview_edits_required")
        if not isinstance(tests, list):
            raise CodingPreviewError("preview_tests_must_be_array")
        approved_edits = []
        seen: set[str] = set()
        total = 0
        for raw in edits:
            if not isinstance(raw, Mapping):
                raise CodingPreviewError("invalid_preview_edit")
            if set(raw) != {"path", "operation", "base_sha256", "proposed_sha256", "size_bytes", "content"}:
                raise CodingPreviewError("invalid_preview_edit_fields")
            path = self._repository.validate_target_path(raw["path"])
            operation = raw["operation"]
            if operation not in ("create", "update"):
                raise CodingPreviewError("unsupported_approved_operation:" + path)
            if path.casefold() in seen:
                raise CodingPreviewError("duplicate_approved_path:" + path)
            seen.add(path.casefold())
            content = raw["content"]
            size = validate_generated_text(content, path, self._runtime_policy)
            total += size
            if total > self._runtime_policy.max_total_generated_bytes:
                raise CodingPreviewError("approved_content_too_large")
            proposed_hash = sha256_text(content)
            if raw["proposed_sha256"] != proposed_hash or raw["size_bytes"] != size:
                raise CodingPreviewError("approved_edit_hash_mismatch:" + path)
            base_hash = raw["base_sha256"]
            if operation == "create" and base_hash is not None:
                raise CodingPreviewError("approved_create_base_must_be_null:" + path)
            if operation == "update" and (
                not isinstance(base_hash, str) or len(base_hash) != 64
            ):
                raise CodingPreviewError("approved_update_base_required:" + path)
            approved_edits.append({
                "path": path,
                "operation": operation,
                "base_sha256": base_hash,
                "proposed_sha256": proposed_hash,
                "size_bytes": size,
                "content": content,
            })
        test_ids = []
        for raw in tests:
            if not isinstance(raw, Mapping) or not isinstance(raw.get("test_id"), str):
                raise CodingPreviewError("invalid_preview_test")
            test_id = raw["test_id"]
            if test_id not in self._tests:
                raise CodingPreviewError("untrusted_execution_test:" + test_id)
            if raw.get("execution_performed") is not False:
                raise CodingPreviewError("preview_test_already_executed:" + test_id)
            test_ids.append(test_id)
        if len(test_ids) != len(set(test_ids)):
            raise CodingPreviewError("duplicate_execution_test_id")
        return {
            "request_id": request_id,
            "context_fingerprint": context["fingerprint"],
            "edits": approved_edits,
            "test_ids": sorted(test_ids),
        }

    def issue_approval(self, preview: Mapping[str, Any], *, now: int | None = None) -> dict[str, Any]:
        """Host-only action to call after a person approves the displayed diff."""
        material = self._approved_material(preview)
        issued_at = int(time.time() if now is None else now)
        approval = {
            "schema_version": 1,
            "request_id": material["request_id"],
            "preview_sha256": hashlib.sha256(_canonical(material)).hexdigest(),
            "issued_at": issued_at,
            "expires_at": issued_at + self._execution_policy.approval_ttl_seconds,
            "nonce": secrets.token_hex(16),
        }
        approval["signature"] = hmac.digest(self._approval_key, _canonical(approval), "sha256").hex()
        return approval

    def _verify_approval(self, material: Mapping[str, Any], approval: Mapping[str, Any], now: int) -> str:
        if not isinstance(approval, Mapping):
            raise CodingPreviewError("approval_must_be_object")
        required = {"schema_version", "request_id", "preview_sha256", "issued_at", "expires_at", "nonce", "signature"}
        if set(approval) != required or approval.get("schema_version") != 1:
            raise CodingPreviewError("invalid_approval_shape")
        signature = approval.get("signature")
        unsigned = {key: approval[key] for key in approval if key != "signature"}
        expected = hmac.digest(self._approval_key, _canonical(unsigned), "sha256").hex()
        if not isinstance(signature, str) or not hmac.compare_digest(signature, expected):
            raise CodingPreviewError("approval_signature_invalid")
        if approval["request_id"] != material["request_id"]:
            raise CodingPreviewError("approval_request_mismatch")
        digest = hashlib.sha256(_canonical(material)).hexdigest()
        if not hmac.compare_digest(str(approval["preview_sha256"]), digest):
            raise CodingPreviewError("approval_preview_mismatch")
        issued_at, expires_at = approval["issued_at"], approval["expires_at"]
        if not isinstance(issued_at, int) or not isinstance(expires_at, int) or expires_at <= issued_at:
            raise CodingPreviewError("approval_time_invalid")
        if now < issued_at - 5 or now > expires_at:
            raise CodingPreviewError("approval_expired")
        nonce = approval.get("nonce")
        if not isinstance(nonce, str) or len(nonce) != 32:
            raise CodingPreviewError("approval_nonce_invalid")
        if nonce in self._consumed:
            raise CodingPreviewError("approval_already_consumed")
        return nonce

    def _snapshot_for_edits(self, edits: list[dict[str, Any]]):
        return self._repository.collect(
            {"path": edit["path"], "operation": edit["operation"]} for edit in edits
        )

    def _copy_to_stage(self, destination: Path) -> None:
        source = self._repository.root
        blocked = set(self._runtime_policy.blocked_directory_names)
        count = 0
        total = 0
        for current, directories, filenames in os.walk(source, topdown=True, followlinks=False):
            current_path = Path(current)
            relative = current_path.relative_to(source)
            kept = []
            for name in directories:
                candidate = current_path / name
                if name in blocked:
                    continue
                if candidate.is_symlink():
                    raise CodingPreviewError("staging_symlink_forbidden:" + (relative / name).as_posix())
                kept.append(name)
            directories[:] = kept
            target_dir = destination / relative
            target_dir.mkdir(parents=True, exist_ok=True)
            for name in filenames:
                source_file = current_path / name
                relative_file = relative / name
                info = source_file.lstat()
                if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise CodingPreviewError("staging_non_regular_file:" + relative_file.as_posix())
                count += 1
                total += info.st_size
                if count > self._execution_policy.max_staging_files:
                    raise CodingPreviewError("staging_file_limit_exceeded")
                if total > self._execution_policy.max_staging_bytes:
                    raise CodingPreviewError("staging_byte_limit_exceeded")
                shutil.copy2(source_file, target_dir / name)

    @staticmethod
    def _write_edit(root: Path, edit: Mapping[str, Any]) -> None:
        target = root.joinpath(*PurePosixPath(edit["path"]).parts)
        if not target.parent.exists() or not target.parent.is_dir() or target.parent.is_symlink():
            raise CodingPreviewError("approved_parent_directory_missing:" + edit["path"])
        target.write_text(edit["content"], encoding="utf-8", newline="")

    def _run_tests(self, stage: Path, test_ids: list[str]) -> list[dict[str, Any]]:
        results = []
        environment = {
            "PATH": os.environ.get("PATH", ""),
            "LANG": "C.UTF-8",
            "PYTHONIOENCODING": "utf-8",
            "ZOEOS_STAGED_EXECUTION": "1",
        }
        for test_id in test_ids:
            test = self._tests[test_id]
            started = time.monotonic()
            try:
                completed = subprocess.run(
                    test["argv"], cwd=stage, env=environment, shell=False,
                    stdin=subprocess.DEVNULL, capture_output=True, text=True,
                    timeout=test["timeout_seconds"], check=False,
                )
                exit_code = completed.returncode
                output = (completed.stdout or "") + (completed.stderr or "")
                timed_out = False
            except subprocess.TimeoutExpired as exc:
                exit_code = None
                output = ((exc.stdout or "") if isinstance(exc.stdout, str) else "") + ((exc.stderr or "") if isinstance(exc.stderr, str) else "")
                timed_out = True
            output = output[: self._execution_policy.max_test_output_chars]
            results.append({
                "test_id": test_id,
                "argv": list(test["argv"]),
                "exit_code": exit_code,
                "timed_out": timed_out,
                "passed": exit_code == 0 and not timed_out,
                "duration_ms": int((time.monotonic() - started) * 1000),
                "output": output,
            })
            if not results[-1]["passed"]:
                break
        return results

    def apply(self, preview: Mapping[str, Any], approval: Mapping[str, Any], *, now: int | None = None) -> dict[str, Any]:
        material = self._approved_material(preview)
        current_time = int(time.time() if now is None else now)
        nonce = self._verify_approval(material, approval, current_time)
        edits = material["edits"]
        snapshots = self._snapshot_for_edits(edits)
        for snapshot, edit in zip(snapshots, edits):
            if snapshot.sha256 != edit["base_sha256"]:
                raise CodingPreviewError("repository_changed_since_preview:" + snapshot.path)

        with tempfile.TemporaryDirectory(prefix="zoecode-stage-") as temporary:
            stage = Path(temporary) / "repository"
            self._copy_to_stage(stage)
            for edit in edits:
                self._write_edit(stage, edit)
            tests = self._run_tests(stage, material["test_ids"])
            if any(not result["passed"] for result in tests):
                self._consumed.add(nonce)
                return {
                    "ok": False,
                    "request_id": material["request_id"],
                    "applied": False,
                    "workspace_mutated": False,
                    "tests": tests,
                    "error": "staged_validation_failed",
                }

        self._repository.assert_unchanged(snapshots)
        backups: list[tuple[Path, bytes | None, int | None]] = []
        committed: list[str] = []
        try:
            for edit in edits:
                target = self._repository.root.joinpath(*PurePosixPath(edit["path"]).parts)
                original = target.read_bytes() if target.exists() else None
                mode = stat.S_IMODE(target.stat().st_mode) if target.exists() else None
                backups.append((target, original, mode))
                self._write_edit(self._repository.root, edit)
                if sha256_text(target.read_text(encoding="utf-8")) != edit["proposed_sha256"]:
                    raise CodingPreviewError("commit_verification_failed:" + edit["path"])
                if mode is not None:
                    os.chmod(target, mode)
                committed.append(edit["path"])
        except Exception:
            for target, original, mode in reversed(backups):
                if original is None:
                    target.unlink(missing_ok=True)
                else:
                    target.write_bytes(original)
                    if mode is not None:
                        os.chmod(target, mode)
            self._consumed.add(nonce)
            raise
        self._consumed.add(nonce)
        return {
            "ok": True,
            "schema_version": 1,
            "mode": "approved_apply",
            "request_id": material["request_id"],
            "applied": True,
            "workspace_mutated": True,
            "committed_paths": committed,
            "tests": tests,
            "safety": {
                "explicit_approval_verified": True,
                "approval_single_use": True,
                "context_hash_rechecked": True,
                "staged_validation_passed": True,
                "shell_used": False,
                "model_write_authority": False,
                "model_process_authority": False,
                "deletions_performed": False,
                "renames_performed": False,
                "external_network_access_by_executor": False,
                "os_sandbox_claimed": False,
            },
        }
