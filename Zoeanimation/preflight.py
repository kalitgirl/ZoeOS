"""Read-only dependency checks for the ZoeOS animation sub-skill.

A matching report is not generation permission or proof of a working renderer.
No upstream module is imported, no command is executed and nothing is installed.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import platform
import sys
from dataclasses import asdict, dataclass
from importlib import metadata
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent
REGISTRY = ROOT / "config" / "upstreams.json"
PROFILES = ROOT / "config" / "preflight_profiles.json"
MAX_POLICY_BYTES = 1_000_000
MAX_VERSION_BYTES = 16_384
UNVERIFIED = (
    "transitive_and_optional_dependencies",
    "source_and_model_provenance",
    "gpu_driver_vram_and_precision",
    "model_weights_and_checkpoint_encoder_pairing",
    "workflow_nodes_and_execution",
)


@dataclass(frozen=True)
class Check:
    name: str
    status: str
    detail: str
    installed: str | None = None
    required: str | None = None


@dataclass(frozen=True)
class PreflightReport:
    adapter_id: str
    status: str
    checks: tuple[Check, ...]
    registry_sha256: str | None
    profiles_sha256: str | None
    observation: str

    @property
    def dependency_checks_passed(self) -> bool:
        return self.status == "passed"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "parent_system": "ZoeOS",
            "component_type": "sub_skill",
            "scope": "recorded_dependency_compatibility_only",
            **asdict(self),
            "dependency_checks_passed": self.dependency_checks_passed,
            "generation_ready": False,
            "not_verified": list(UNVERIFIED),
            "python_executable": sys.executable,
            "python_version": platform.python_version(),
            "state_modified": False,
        }


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _read_json(path: Path) -> tuple[dict, str]:
    with path.open("rb") as stream:
        raw = stream.read(MAX_POLICY_BYTES + 1)
    if len(raw) > MAX_POLICY_BYTES:
        raise ValueError("Policy exceeds size limit")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    if not isinstance(data, dict):
        raise ValueError("Policy root must be an object")
    return data, hashlib.sha256(raw).hexdigest()


def _string_list(value: object, field: str) -> list[str]:
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not item.strip() for item in value
    ):
        raise ValueError(f"{field} must be a list of nonempty strings")
    return value


def _source_version(root: Path, filename: str, symbol: str) -> str:
    """Read a literal version declaration, never import or execute source code."""
    base = root.resolve(strict=True)
    relative = Path(filename)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Version file must be relative to the selected source root")
    path = (base / relative).resolve(strict=True)
    if base not in path.parents or not path.is_file():
        raise ValueError("Version file escapes the selected source root")
    with path.open("rb") as stream:
        raw = stream.read(MAX_VERSION_BYTES + 1)
    if len(raw) > MAX_VERSION_BYTES:
        raise ValueError("Version file exceeds size limit")
    module = ast.parse(raw.decode("utf-8"))
    values: list[str] = []
    for node in module.body:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            continue  # A module docstring is harmless.
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == symbol
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            values.append(node.value.value)
        else:
            raise ValueError("Version file is not a literal version declaration")
    if len(values) != 1 or not values[0].strip():
        raise ValueError("Expected exactly one nonempty version declaration")
    return values[0]


def inspect_environment(
    adapter_id: str,
    *,
    registry_path: Path = REGISTRY,
    profiles_path: Path = PROFILES,
    source_root: Path | None = None,
    version_reader: Callable[[str], str] | None = None,
) -> PreflightReport:
    """Check the current interpreter against committed policy, without mutation.

    ``version_reader`` is an injection point for tests or a host-owned inventory.
    Injected observations are labelled and must never be treated as attestation.
    For ComfyUI, run this with its Python interpreter and pass its checkout root.
    The selected root is not itself proof that the interpreter belongs to it.
    """
    checks: list[Check] = []
    registry_hash = profiles_hash = None
    observation = "injected_inventory" if version_reader is not None else "current_interpreter"
    read_version = version_reader if version_reader is not None else metadata.version

    def finish() -> PreflightReport:
        statuses = {check.status for check in checks}
        status = next(
            (item for item in ("blocked", "needs_setup", "needs_validation") if item in statuses),
            "passed" if checks else "needs_validation",
        )
        return PreflightReport(adapter_id, status, tuple(checks), registry_hash, profiles_hash, observation)

    try:
        registry, registry_hash = _read_json(Path(registry_path))
        if type(registry.get("schema_version")) is not int or registry["schema_version"] not in (1, 2):
            raise ValueError("Unsupported upstream registry schema")
        upstreams = registry.get("upstreams")
        excluded = registry.get("excluded_adapters")
        if not isinstance(upstreams, dict) or not isinstance(excluded, dict):
            raise ValueError("Registry requires upstreams and excluded_adapters objects")
        if any(not isinstance(value, str) or not value for value in excluded.values()):
            raise ValueError("Exclusion reasons must be nonempty strings")
        if adapter_id in excluded:
            checks.append(Check("project_policy", "blocked", excluded[adapter_id]))
            return finish()
        spec = upstreams.get(adapter_id)
        if not isinstance(spec, dict):
            checks.append(Check("project_policy", "blocked", "Unknown adapter"))
            return finish()
        for key in ("local_personal_enabled", "uk_personal_use_compatible"):
            if type(spec.get(key)) is not bool:
                raise ValueError(f"{key} must be an explicit boolean")
            if spec[key] is not True:
                checks.append(Check("project_policy", "blocked", f"{key} is false in the registry"))
                return finish()
        if type(spec.get("requires_territory_confirmation", False)) is not bool:
            raise ValueError("requires_territory_confirmation must be boolean")
        if spec.get("requires_territory_confirmation", False):
            checks.append(Check("project_policy", "blocked", "This checker does not grant territory overrides"))
            return finish()
        constraints = _string_list(spec.get("dependency_constraints"), "dependency_constraints")
        checks.append(Check("project_policy", "passed", "Matches the committed private-use registry flags; not a legal opinion"))
        profiles, profiles_hash = _read_json(Path(profiles_path))
        if type(profiles.get("schema_version")) is not int or profiles["schema_version"] != 1:
            raise ValueError("Unsupported preflight profile schema")
        if not isinstance(profiles.get("profiles"), dict):
            raise ValueError("profiles must be an object")
        profile = profiles["profiles"].get(adapter_id)
        if profile is None:
            checks.append(Check("profile", "needs_validation", "No dependency probe implemented for this adapter"))
            return finish()
        if not isinstance(profile, dict):
            raise ValueError("Adapter profile must be an object")
        distributions = _string_list(profile.get("version_distributions"), "version_distributions")
        extra_requirements = _string_list(profile.get("additional_requirements"), "additional_requirements")
        distribution_constraints = profile.get("distribution_constraints", {})
        if not isinstance(distribution_constraints, dict) or any(
            not isinstance(name, str) or name not in distributions
            or not isinstance(value, str) or not value.strip()
            for name, value in distribution_constraints.items()
        ):
            raise ValueError("distribution_constraints must map declared distributions to nonempty specifiers")
        source = profile.get("source_version")
        if bool(distributions) == (source is not None):
            raise ValueError("Profile must use exactly one of distribution or source-file version detection")
        if source is not None and (
            not isinstance(source, dict)
            or not isinstance(source.get("file"), str) or not source["file"]
            or not isinstance(source.get("symbol"), str) or not source["symbol"].isidentifier()
        ):
            raise ValueError("Invalid source version descriptor")
        recommended = spec.get("recommended_version")
        if not isinstance(recommended, str) or not recommended.strip():
            raise ValueError("Profile requires an explicit recommended_version in the registry")
    except (OSError, UnicodeError, ValueError, TypeError, RecursionError) as exc:
        checks.append(Check("policy", "blocked", f"Cannot validate policy ({type(exc).__name__})"))
        return finish()

    # Packaging is optional to the parent app, required only for these version checks.
    try:
        from packaging.requirements import InvalidRequirement, Requirement
        from packaging.specifiers import SpecifierSet
        from packaging.version import InvalidVersion, Version
    except ImportError:
        checks.append(Check("packaging", "needs_setup", "Install Zoeanimation/requirements-preflight.txt in the selected backend environment"))
        return finish()

    target: Version | None = None
    try:
        # Some adapter registry versions are dated model revisions rather than
        # PEP 440 package versions. Parse a semantic target only when at least
        # one distribution is pinned to recommended_version or source_version
        # is compared against that target.
        needs_pinned_target = source is not None or any(
            distribution not in distribution_constraints for distribution in distributions
        )
        if needs_pinned_target:
            target = Version(recommended)
            if target.is_prerelease or target.is_devrelease or target.local is not None:
                raise ValueError("A stable public recommended version is required")
        for distribution in distributions:
            req = Requirement(distribution)
            if req.url or req.extras or req.marker or str(req.specifier):
                raise ValueError("Version distributions must be bare distribution names")
        for specifier in distribution_constraints.values():
            if not SpecifierSet(specifier):
                raise ValueError("Distribution constraints must be valid version specifiers")
        requirements = [Requirement(text) for text in constraints + extra_requirements]
        if any(req.url or req.extras or req.marker for req in requirements):
            raise ValueError("URL, extra and marker requirements need a dedicated probe")
    except (InvalidVersion, InvalidRequirement, ValueError) as exc:
        checks.append(Check("policy", "blocked", f"Unsupported version policy ({type(exc).__name__})"))
        return finish()

    def check_version(name: str, required: str, *, pinned: bool = False, observed: str | None = None) -> None:
        try:
            value = observed if observed is not None else read_version(name)
        except metadata.PackageNotFoundError:
            checks.append(Check(name, "needs_setup", "Distribution missing from the selected environment", required=required))
            return
        except Exception as exc:
            # Third-party metadata finders may raise their own exception types.
            checks.append(Check(name, "needs_validation", f"Inventory read failed ({type(exc).__name__})", required=required))
            return
        try:
            if not isinstance(value, str) or not value.strip():
                raise ValueError("No version string")
            parsed = Version(value)
        except (InvalidVersion, ValueError):
            checks.append(Check(name, "needs_validation", "Installed metadata has no valid version", required=required))
            return
        if pinned:
            if target is None:
                checks.append(Check(name, "blocked", "No semantic target is available for this pinned version check", value, required))
                return
            matches = parsed == target
            status = "passed" if matches else "needs_validation"
            detail = "Declared version matches the registry target" if matches else "Version differs from the registry target; validate it before promotion"
        else:
            matches = SpecifierSet(required).contains(parsed, prereleases=False)
            status = "passed" if matches else "blocked"
            detail = "Recorded version constraint satisfied" if matches else "Installed version violates the recorded constraint"
        checks.append(Check(name, status, detail, value, required))

    for distribution in distributions:
        if distribution in distribution_constraints:
            check_version(distribution, distribution_constraints[distribution])
        else:
            check_version(distribution, f"=={recommended}", pinned=True)
    if source is not None:
        if source_root is None:
            checks.append(Check("source_version", "needs_setup", "Select the ComfyUI checkout root and run with its Python interpreter"))
        else:
            try:
                observed = _source_version(Path(source_root), source["file"], source["symbol"])
            except (OSError, UnicodeError, ValueError, SyntaxError, RecursionError):
                checks.append(Check("source_version", "needs_validation", "Cannot safely read the declared source version"))
            else:
                check_version("source_version", f"=={recommended}", pinned=True, observed=observed)
    for req in requirements:
        observed = platform.python_version() if req.name.lower() == "python" else None
        check_version(req.name, str(req.specifier), observed=observed)
    return finish()


def inspect_generation_configuration(
    configuration,
    budget,
    inventory,
    *,
    registry_path: Path = REGISTRY,
    profiles_path: Path = PROFILES,
    source_root: Path | None = None,
    version_reader: Callable[[str], str] | None = None,
) -> dict:
    """Combine advisory checks; never authorise generation or download weights.

    Resource observations and budgets are caller supplied, not attested hardware
    measurements. A passing result does not establish model-specific permission.
    """
    from .resource_budget import inspect_resources

    dependency = inspect_environment(
        configuration.adapter,
        registry_path=registry_path,
        profiles_path=profiles_path,
        source_root=source_root,
        version_reader=version_reader,
    ).to_dict()
    resources = inspect_resources(configuration, budget, inventory)
    statuses = (dependency["status"], resources["status"])
    status = next(
        (item for item in ("blocked", "needs_setup", "needs_validation")
         if item in statuses),
        "passed" if all(item == "passed" for item in statuses) else "needs_validation",
    )
    return {
        "schema_version": 1,
        "scope": "dependency_and_supplied_resource_diagnostics",
        "adapter_id": configuration.adapter,
        "configuration": asdict(configuration),
        "status": status,
        "dependency": dependency,
        "resources": resources,
        "not_verified": [
            "model_specific_licence_and_provenance",
            "checkpoint_integrity_and_component_pairing",
            "live_hardware_and_budget_evidence",
            "workflow_execution_and_character_preservation",
        ],
        "generation_ready": False,
        "state_modified": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only ZoeOS animation dependency preflight")
    parser.add_argument("adapter", help="ltx2, diffusers or comfyui")
    parser.add_argument("--source-root", type=Path, help="ComfyUI checkout; use that backend's Python environment")
    args = parser.parse_args(argv)
    report = inspect_environment(args.adapter, source_root=args.source_root)
    print(json.dumps(report.to_dict(), indent=2))
    # Success applies only to the explicitly named dependency-check scope.
    return 0 if report.dependency_checks_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
