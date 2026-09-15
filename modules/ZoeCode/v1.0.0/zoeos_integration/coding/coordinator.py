from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from pathlib import Path
from typing import Any
import hashlib
import json

from .diffing import sha256_text, unified_file_diff
from .errors import CodingPreviewError, CodingRepositoryError, CodingSchemaError
from .policy import CodingRuntimePolicy
from .repository import (
    ReadOnlyRepository,
    contains_secret_material,
    normalize_relative_path,
    validate_generated_text,
)
from .schemas import (
    CHANGE_PLAN_SCHEMA,
    IMPLEMENTATION_SCHEMA,
    PROMPT_TO_SPEC_SCHEMA,
    validate_implementation_shape,
    validate_plan_shape,
    validate_spec,
)


StructuredGenerate = Callable[[str, dict[str, Any], dict[str, Any]], Mapping[str, Any]]


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _default_registry_path() -> Path:
    return Path(__file__).resolve().parents[2] / "TRUSTED_TEST_REGISTRY.json"


def _load_default_registry() -> Mapping[str, Any]:
    path = _default_registry_path()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CodingPreviewError("trusted_test_registry_unavailable") from exc
    if not isinstance(raw, Mapping):
        raise CodingPreviewError("trusted_test_registry_must_be_object")
    return raw


def _validate_test_registry(raw: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    if "tests" in raw:
        if raw.get("execution_enabled", False) is not False:
            raise CodingPreviewError("trusted_test_registry_execution_must_be_disabled")
        source = raw["tests"]
    else:
        source = raw
    if not isinstance(source, Mapping):
        raise CodingPreviewError("trusted_tests_must_be_object")
    result: dict[str, dict[str, Any]] = {}
    for test_id, entry in source.items():
        if not isinstance(test_id, str) or not test_id or len(test_id) > 80 or not all(c.isalnum() or c in "_-" for c in test_id):
            raise CodingPreviewError("invalid_trusted_test_id")
        if not isinstance(entry, Mapping):
            raise CodingPreviewError("invalid_trusted_test_entry:" + test_id)
        allowed_keys = {"description", "argv", "timeout_seconds", "working_directory"}
        if set(entry) - allowed_keys:
            raise CodingPreviewError("unknown_trusted_test_fields:" + test_id)
        description = entry.get("description")
        argv = entry.get("argv")
        if not isinstance(description, str) or not description.strip() or len(description) > 300:
            raise CodingPreviewError("invalid_trusted_test_description:" + test_id)
        if not isinstance(argv, list) or not argv or len(argv) > 16 or not all(isinstance(x, str) and x and len(x) <= 256 for x in argv):
            raise CodingPreviewError("invalid_trusted_test_argv:" + test_id)
        timeout = entry.get("timeout_seconds", 120)
        if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= 600:
            raise CodingPreviewError("invalid_trusted_test_timeout:" + test_id)
        working_directory = entry.get("working_directory", ".")
        if working_directory != ".":
            raise CodingPreviewError("trusted_test_working_directory_must_be_root:" + test_id)
        result[test_id] = {
            "description": description.strip(),
            "argv": list(argv),
            "timeout_seconds": timeout,
            "working_directory": ".",
        }
    return result


class CodingPreviewCoordinator:
    """Orchestrate a local structured model into a hash-bound, non-applying preview."""

    component_version = "0.60.0"

    def __init__(
        self,
        repository_root: str | Path,
        structured_generate: StructuredGenerate,
        *,
        runtime_policy: CodingRuntimePolicy | Mapping[str, Any] | None = None,
        trusted_tests: Mapping[str, Any] | None = None,
    ):
        if not callable(structured_generate):
            raise CodingPreviewError("structured_generate_callable_required")
        if runtime_policy is None:
            policy = CodingRuntimePolicy()
        elif isinstance(runtime_policy, CodingRuntimePolicy):
            policy = CodingRuntimePolicy.constrain(runtime_policy)
        else:
            policy = CodingRuntimePolicy.from_mapping(runtime_policy)
        self._policy = policy
        self._repository = ReadOnlyRepository(repository_root, policy)
        self._structured_generate = structured_generate
        self._trusted_tests = _validate_test_registry(trusted_tests if trusted_tests is not None else _load_default_registry())

    def health(self) -> dict[str, Any]:
        return {
            "ok": True,
            "component": "zoecode_preview",
            "component_version": self.component_version,
            "policy_version": self._policy.version,
            "mode": "preview_only",
            "generator_configured": True,
            "api_keys_required": False,
            "external_network_access": False,
            "loopback_model_transport_used": True,
            "write_capability": False,
            "shell_capability": False,
            "test_execution_capability": False,
            "execution_authority": False,
            "limits": self._policy.limits_dict(),
            "trusted_test_ids": sorted(self._trusted_tests),
        }

    def _generate(self, stage: str, payload: dict[str, Any], schema: dict[str, Any]) -> Mapping[str, Any]:
        try:
            result = self._structured_generate(stage, deepcopy(payload), deepcopy(schema))
        except CodingPreviewError:
            raise
        except Exception as exc:
            raise CodingPreviewError("structured_generation_failed:" + stage + ":" + type(exc).__name__) from exc
        if not isinstance(result, Mapping):
            raise CodingSchemaError("structured_generation_result_must_be_object:" + stage)
        return deepcopy(dict(result))

    def _declared_paths(self, declared_paths: Sequence[str] | None) -> tuple[str, ...] | None:
        if declared_paths is None:
            return None
        if isinstance(declared_paths, (str, bytes)) or not isinstance(declared_paths, Sequence):
            raise CodingPreviewError("declared_paths_must_be_array")
        if len(declared_paths) > self._policy.max_declared_paths:
            raise CodingPreviewError("too_many_declared_paths")
        normalized = []
        folded_seen: set[str] = set()
        for raw in declared_paths:
            path = normalize_relative_path(raw, self._policy)
            path = self._repository.validate_target_path(path)
            folded = path.casefold()
            if folded in folded_seen:
                raise CodingPreviewError("duplicate_declared_path:" + path)
            normalized.append(path)
            folded_seen.add(folded)
        return tuple(normalized)

    def preview(self, prompt: str, declared_paths: Sequence[str] | None = None) -> dict[str, Any]:
        if not isinstance(prompt, str) or not prompt.strip():
            raise CodingPreviewError("coding_prompt_required")
        if len(prompt) > self._policy.max_prompt_chars:
            raise CodingPreviewError("coding_prompt_too_long")
        if any(
            (ord(char) < 32 and char not in "\t\r\n")
            or ord(char) == 127
            or 0x202A <= ord(char) <= 0x202E
            or 0x2066 <= ord(char) <= 0x2069
            for char in prompt
        ):
            raise CodingPreviewError("coding_prompt_contains_unsafe_control")
        if contains_secret_material(prompt):
            raise CodingPreviewError("secret_material_in_prompt_forbidden")
        declared = self._declared_paths(declared_paths)

        spec_raw = self._generate(
            "prompt_to_spec",
            {
                "prompt": prompt,
                "mode": "preview_only",
                "requirements": {
                    "offline": True,
                    "api_keys": False,
                    "execution_authority": False,
                },
            },
            PROMPT_TO_SPEC_SCHEMA,
        )
        spec = validate_spec(spec_raw, self._policy)

        plan_raw = self._generate(
            "change_plan",
            {
                "spec": spec,
                "declared_paths": list(declared) if declared is not None else None,
                "trusted_test_ids": sorted(self._trusted_tests),
                "limits": {"max_files": self._policy.max_files, "max_tests": self._policy.max_tests},
                "prohibited_actions": ["command", "delete", "rename", "write", "apply"],
            },
            CHANGE_PLAN_SCHEMA,
        )
        plan = validate_plan_shape(plan_raw, self._policy)
        planned_seen: set[str] = set()
        for item in plan["files"]:
            item["path"] = self._repository.validate_target_path(item["path"])
            folded = item["path"].casefold()
            if folded in planned_seen:
                raise CodingPreviewError("duplicate_planned_path:" + item["path"])
            planned_seen.add(folded)
            if declared is not None and item["path"] not in declared:
                raise CodingPreviewError("planned_path_not_declared:" + item["path"])
        if len(set(plan["test_ids"])) != len(plan["test_ids"]):
            raise CodingPreviewError("duplicate_test_id")
        for test_id in plan["test_ids"]:
            if test_id not in self._trusted_tests:
                raise CodingPreviewError("untrusted_test_id:" + test_id)
        plan["files"].sort(key=lambda item: (item["path"].casefold(), item["path"]))
        plan["test_ids"].sort()

        snapshots = self._repository.collect(plan["files"])
        context_entries = sorted(
            (snapshot.manifest_entry() for snapshot in snapshots),
            key=lambda item: (str(item["path"]).casefold(), str(item["path"])),
        )
        context_fingerprint = _fingerprint(context_entries)
        context_payload = [snapshot.model_context() for snapshot in snapshots]

        implementation_raw = self._generate(
            "implementation",
            {
                "spec": spec,
                "plan": plan,
                "context_fingerprint": context_fingerprint,
                "files": context_payload,
                "requirements": {
                    "full_file_content_only": True,
                    "base_sha256_required_for_updates": True,
                    "base_sha256_null_for_creates": True,
                    "project_commands_forbidden": True,
                    "deletes_forbidden": True,
                    "renames_forbidden": True,
                },
            },
            IMPLEMENTATION_SCHEMA,
        )
        implementation = validate_implementation_shape(implementation_raw, self._policy)

        snapshot_by_path = {snapshot.path: snapshot for snapshot in snapshots}
        plan_by_path = {item["path"]: item for item in plan["files"]}
        edit_paths: set[str] = set()
        total_generated = 0
        proposed_edits = []
        diffs = []
        validated_edits: dict[str, dict[str, Any]] = {}
        for edit in implementation["edits"]:
            edit["path"] = self._repository.validate_target_path(edit["path"])
            path = edit["path"]
            folded = path.casefold()
            if folded in edit_paths:
                raise CodingPreviewError("duplicate_implementation_path:" + path)
            edit_paths.add(folded)
            if path not in plan_by_path:
                raise CodingPreviewError("implementation_path_not_planned:" + path)
            if edit["operation"] != plan_by_path[path]["operation"]:
                raise CodingPreviewError("implementation_operation_mismatch:" + path)
            snapshot = snapshot_by_path[path]
            if edit["base_sha256"] != snapshot.sha256:
                raise CodingPreviewError("implementation_base_sha256_mismatch:" + path)
            validated_edits[path] = edit
        if edit_paths != {path.casefold() for path in plan_by_path}:
            missing = sorted(path for path in plan_by_path if path not in validated_edits)
            raise CodingPreviewError("planned_files_missing_implementation:" + ",".join(missing))
        for path in sorted(validated_edits, key=lambda value: (value.casefold(), value)):
            edit = validated_edits[path]
            snapshot = snapshot_by_path[path]
            size_bytes = validate_generated_text(edit["content"], path, self._policy)
            total_generated += size_bytes
            if total_generated > self._policy.max_total_generated_bytes:
                raise CodingPreviewError("total_generated_content_too_large")
            proposed_hash = sha256_text(edit["content"])
            diff = unified_file_diff(path, edit["operation"], snapshot.content, edit["content"])
            if len(diff) > self._policy.max_diff_chars:
                raise CodingPreviewError("generated_diff_too_large:" + path)
            if not diff:
                raise CodingPreviewError("no_effective_change:" + path)
            proposed_edits.append({
                "path": path,
                "operation": edit["operation"],
                "base_sha256": snapshot.sha256,
                "proposed_sha256": proposed_hash,
                "size_bytes": size_bytes,
                "content": edit["content"],
            })
            diffs.append({
                "path": path,
                "operation": edit["operation"],
                "base_sha256": snapshot.sha256,
                "proposed_sha256": proposed_hash,
                "unified_diff": diff,
            })
        if not any(item["unified_diff"] for item in diffs):
            raise CodingPreviewError("no_effective_changes")

        self._repository.assert_unchanged(snapshots)
        test_preview = [
            {
                "test_id": test_id,
                **deepcopy(self._trusted_tests[test_id]),
                "execution_performed": False,
            }
            for test_id in plan["test_ids"]
        ]
        request_material = {
            "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
            "spec": spec,
            "plan": plan,
            "context_fingerprint": context_fingerprint,
            "proposed_hashes": {item["path"]: item["proposed_sha256"] for item in proposed_edits},
        }
        request_id = "zoecode_" + _fingerprint(request_material)[:24]
        return {
            "schema_version": 1,
            "mode": "preview_only",
            "request_id": request_id,
            "spec": spec,
            "plan": plan,
            "context_manifest": {
                "fingerprint": context_fingerprint,
                "total_bytes": sum(snapshot.size_bytes for snapshot in snapshots),
                "files": context_entries,
            },
            "implementation_summary": implementation["summary"],
            "proposed_edits": proposed_edits,
            "diffs": diffs,
            "test_preview": test_preview,
            "proposal_only": True,
            "applied": False,
            "apply_supported": False,
            "workspace_mutated": False,
            "project_commands_executed": [],
            "tests_executed": [],
            "execution_authority": False,
            "safety": {
                "read_only": True,
                "context_hash_bound": True,
                "active_files_written": False,
                "workspace_mutated": False,
                "shell_executed": False,
                "project_commands_executed": False,
                "tests_executed": False,
                "deletions_performed": False,
                "renames_performed": False,
                "external_network_access": False,
                "loopback_model_transport_used": True,
                "api_keys_required": False,
                "secret_scan_passed": True,
                "secret_scan_best_effort": True,
                "symlinks_followed": False,
                "binaries_read": False,
                "context_fingerprint": context_fingerprint,
            },
        }

    def run(self, prompt: str, declared_paths: Sequence[str] | None = None) -> dict[str, Any]:
        """Compatibility alias for preview; it intentionally grants no execution authority."""
        return self.preview(prompt, declared_paths=declared_paths)
