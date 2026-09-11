from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Mapping

from .errors import CodingPreviewError


_DEFAULT_EXTENSIONS = (
    ".c", ".cc", ".cfg", ".cpp", ".cs", ".css", ".csv", ".go", ".gradle",
    ".h", ".hpp", ".html", ".ini", ".java", ".js", ".json", ".jsx", ".kt",
    ".kts", ".md", ".mjs", ".mm", ".php", ".plist", ".properties", ".py",
    ".rb", ".rs", ".sh", ".sql", ".swift", ".toml", ".ts", ".tsx", ".txt",
    ".xml", ".yaml", ".yml",
)
_DEFAULT_SPECIAL_FILENAMES = (
    ".dockerignore", ".editorconfig", ".gitignore", ".npmignore", "Dockerfile",
    "Gemfile", "LICENSE", "Makefile", "Procfile", "README",
)
_DEFAULT_BLOCKED_DIRECTORIES = (
    ".git", ".hg", ".svn", ".venv", ".zoeos_runtime", "__pycache__", "build", "dist",
    "node_modules", "vendor", "venv",
)


@dataclass(frozen=True)
class CodingRuntimePolicy:
    """Non-relaxable limits for the read-only ZoeCode preview runtime."""

    version: str = "1.0.0"
    max_prompt_chars: int = 16_000
    max_declared_paths: int = 20
    max_files: int = 12
    max_path_chars: int = 240
    max_path_component_chars: int = 128
    max_file_bytes: int = 256_000
    max_total_context_bytes: int = 1_000_000
    max_generated_file_bytes: int = 512_000
    max_total_generated_bytes: int = 2_000_000
    max_diff_chars: int = 2_000_000
    max_tests: int = 12
    max_acceptance_criteria: int = 12
    max_constraints: int = 12
    allowed_text_extensions: tuple[str, ...] = _DEFAULT_EXTENSIONS
    allowed_special_filenames: tuple[str, ...] = _DEFAULT_SPECIAL_FILENAMES
    blocked_directory_names: tuple[str, ...] = _DEFAULT_BLOCKED_DIRECTORIES

    @classmethod
    def constrain(cls, candidate: "CodingRuntimePolicy") -> "CodingRuntimePolicy":
        """Validate a directly constructed policy with the same non-relaxation rules."""
        if not isinstance(candidate, cls):
            raise CodingPreviewError("invalid_runtime_policy")
        defaults = cls()
        for name in (
            "max_prompt_chars", "max_declared_paths", "max_files", "max_path_chars",
            "max_path_component_chars", "max_file_bytes", "max_total_context_bytes",
            "max_generated_file_bytes", "max_total_generated_bytes", "max_diff_chars",
            "max_tests", "max_acceptance_criteria", "max_constraints",
        ):
            value = getattr(candidate, name)
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= getattr(defaults, name):
                raise CodingPreviewError("runtime_limit_relaxation_forbidden:" + name)
        if not set(candidate.allowed_text_extensions) <= set(defaults.allowed_text_extensions):
            raise CodingPreviewError("runtime_extension_relaxation_forbidden")
        if not set(candidate.allowed_special_filenames) <= set(defaults.allowed_special_filenames):
            raise CodingPreviewError("runtime_filename_relaxation_forbidden")
        if not set(defaults.blocked_directory_names) <= set(candidate.blocked_directory_names):
            raise CodingPreviewError("runtime_blocked_directory_relaxation_forbidden")
        return candidate

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "CodingRuntimePolicy":
        """Load a policy mapping while refusing any relaxation of safety defaults."""
        if not isinstance(raw, Mapping):
            raise CodingPreviewError("runtime_policy_must_be_object")
        if raw.get("mode", "preview_only") != "preview_only":
            raise CodingPreviewError("runtime_policy_mode_must_be_preview_only")

        locked_false = {
            "active_file_writes", "shell_execution", "project_command_execution", "test_execution",
            "file_delete", "file_rename", "symlink_reads", "binary_reads", "secret_reads",
            "external_network_access", "api_keys", "patch_application", "execution_authority",
        }
        capabilities = raw.get("capabilities", {})
        if not isinstance(capabilities, Mapping):
            raise CodingPreviewError("runtime_policy_capabilities_must_be_object")
        for key in locked_false:
            if key in capabilities and capabilities[key] is not False:
                raise CodingPreviewError("unsafe_runtime_capability:" + key)
        if "loopback_model_transport_used" in capabilities and capabilities["loopback_model_transport_used"] is not True:
            raise CodingPreviewError("loopback_model_transport_required")
        if "secret_scan_best_effort" in capabilities and capabilities["secret_scan_best_effort"] is not True:
            raise CodingPreviewError("secret_scan_must_be_best_effort")

        defaults = cls()
        limits = raw.get("limits", {})
        if not isinstance(limits, Mapping):
            raise CodingPreviewError("runtime_policy_limits_must_be_object")
        values: dict[str, Any] = {}
        for name in (
            "max_prompt_chars", "max_declared_paths", "max_files", "max_path_chars",
            "max_path_component_chars", "max_file_bytes", "max_total_context_bytes",
            "max_generated_file_bytes", "max_total_generated_bytes", "max_diff_chars",
            "max_tests", "max_acceptance_criteria", "max_constraints",
        ):
            if name not in limits:
                continue
            value = limits[name]
            ceiling = getattr(defaults, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise CodingPreviewError("invalid_runtime_limit:" + name)
            if value > ceiling:
                raise CodingPreviewError("runtime_limit_relaxation_forbidden:" + name)
            values[name] = value

        paths = raw.get("path_policy", {})
        if not isinstance(paths, Mapping):
            raise CodingPreviewError("runtime_path_policy_must_be_object")
        if "allowed_text_extensions" in paths:
            requested = tuple(paths["allowed_text_extensions"])
            if not requested or any(x not in defaults.allowed_text_extensions for x in requested):
                raise CodingPreviewError("runtime_extension_relaxation_forbidden")
            values["allowed_text_extensions"] = requested
        if "allowed_special_filenames" in paths:
            requested_names = tuple(paths["allowed_special_filenames"])
            if any(x not in defaults.allowed_special_filenames for x in requested_names):
                raise CodingPreviewError("runtime_filename_relaxation_forbidden")
            values["allowed_special_filenames"] = requested_names
        if "blocked_directory_names" in paths:
            supplied = paths["blocked_directory_names"]
            if not isinstance(supplied, list) or not all(isinstance(x, str) and x for x in supplied):
                raise CodingPreviewError("invalid_blocked_directory_names")
            values["blocked_directory_names"] = tuple(sorted(set(defaults.blocked_directory_names) | set(supplied)))

        version = raw.get("policy_version") or raw.get("version")
        if version is not None:
            if not isinstance(version, str) or not version.strip():
                raise CodingPreviewError("invalid_runtime_policy_version")
            values["version"] = version.strip()
        return cls.constrain(replace(defaults, **values))

    def limits_dict(self) -> dict[str, int]:
        return {
            "max_prompt_chars": self.max_prompt_chars,
            "max_declared_paths": self.max_declared_paths,
            "max_files": self.max_files,
            "max_file_bytes": self.max_file_bytes,
            "max_total_context_bytes": self.max_total_context_bytes,
            "max_generated_file_bytes": self.max_generated_file_bytes,
            "max_total_generated_bytes": self.max_total_generated_bytes,
            "max_diff_chars": self.max_diff_chars,
            "max_tests": self.max_tests,
        }
