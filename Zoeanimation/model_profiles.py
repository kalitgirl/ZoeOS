"""Offline model catalog and file-presence checks for Zoe Animation Studio.

Presence checks do not load, download or verify a model, or enable generation.
"""
from __future__ import annotations

import argparse
import errno
import json
import os
from pathlib import Path, PurePosixPath
from typing import Mapping

from .preflight import _read_json

REGISTRY = Path(__file__).resolve().parent / "config" / "model_profiles.json"
ROLES = {"high_noise", "low_noise"}
NOT_VERIFIED = (
    "safetensors_content_and_integrity",
    "file_hashes_and_source_provenance",
    "base_checkpoints_text_encoder_and_vae",
    "comfyui_workflow_nodes",
    "gpu_driver_vram_and_precision",
    "runtime_execution_and_output",
)


def _catalog() -> dict:
    catalog, _ = _read_json(REGISTRY)
    if type(catalog.get("schema_version")) is not int or catalog["schema_version"] != 1:
        raise ValueError("Unsupported model profile registry schema")
    profiles = catalog.get("profiles")
    if not isinstance(profiles, dict):
        raise ValueError("Model profile registry requires a profiles object")
    for profile_id, profile in profiles.items():
        if not isinstance(profile_id, str) or not profile_id.strip() or not isinstance(profile, dict):
            raise ValueError("Invalid model profile entry")
        if not isinstance(profile.get("name"), str) or not profile["name"].strip():
            raise ValueError("Model profile requires a name")
        if profile.get("artifact_type") != "paired_lora":
            raise ValueError("Unsupported model profile artifact type")
        env_name = profile.get("local_models_env")
        if not isinstance(env_name, str) or not env_name.isidentifier():
            raise ValueError("Model profile requires a local_models_env variable")
        files = profile.get("files")
        if not isinstance(files, list) or len(files) != 2:
            raise ValueError("Paired LoRA profile requires two files")
        roles, paths = set(), set()
        for item in files:
            if not isinstance(item, dict) or item.get("role") not in ROLES:
                raise ValueError("Invalid paired LoRA role")
            filename, relative = item.get("filename"), item.get("relative_path")
            if (
                not isinstance(filename, str) or not filename or "/" in filename or "\\" in filename or "\x00" in filename
                or filename in {".", ".."} or not isinstance(relative, str) or not relative
                or "\\" in relative or "\x00" in relative or PurePosixPath(relative).is_absolute()
                or any(part in {"", ".", ".."} for part in relative.split("/"))
                or PurePosixPath(relative).name != filename
            ):
                raise ValueError("Model file path must be relative and match its filename")
            if type(item.get("size_bytes")) is not int or item["size_bytes"] <= 0:
                raise ValueError("Model file requires a positive recorded size")
            roles.add(item["role"])
            paths.add(relative)
        if roles != ROLES or len(paths) != 2:
            raise ValueError("Paired LoRA profile requires distinct high- and low-noise files")
    return profiles


def list_profiles() -> list[dict]:
    """Return catalog records, sorted by profile ID; no environment is inspected."""
    return [{**profile, "profile_id": key} for key, profile in sorted(_catalog().items())]


def get_profile(profile_id: str) -> dict:
    profiles = _catalog()
    if profile_id not in profiles:
        raise ValueError(f"Unknown animation model profile: {profile_id}")
    return {**profiles[profile_id], "profile_id": profile_id}


def inspect_profile(
    profile_id: str, *, models_root: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> dict:
    """Check both recorded file sizes under a ComfyUI models directory, read-only."""
    profile = get_profile(profile_id)
    if models_root is None:
        inventory = os.environ if env is None else env
        models_root = inventory.get(profile["local_models_env"]) or None
    root = None
    if models_root is not None:
        selected = Path(models_root).expanduser()
        try:
            # Python 3.13 non-strict resolution no longer raises on symlink loops.
            root = selected.resolve(strict=True)
        except FileNotFoundError:
            # An absent model directory is a legitimate needs_setup result.
            root = selected.resolve()
        except RuntimeError as exc:
            raise ValueError("Symlink loop in selected models directory") from exc
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise ValueError("Symlink loop in selected models directory") from exc
            raise
    checks = []
    for item in profile["files"]:
        path = root / item["relative_path"] if root is not None else None
        check = {
            "role": item["role"], "status": "needs_setup",
            "path": str(path) if path is not None else None,
            "expected_size_bytes": item["size_bytes"], "observed_size_bytes": None,
            "detail": f"Set {profile['local_models_env']} or pass models_root",
        }
        if path is not None:
            try:
                resolved = path.resolve()
                if not resolved.is_relative_to(root):
                    check["detail"] = "Model file path escapes the selected models directory"
                elif not resolved.is_file():
                    check["detail"] = "Model file is missing or is not a regular file"
                else:
                    size = resolved.stat().st_size
                    check["observed_size_bytes"] = size
                    if size == item["size_bytes"]:
                        check.update(status="passed", detail="Recorded file size matches; content and hash unverified")
                    else:
                        check["detail"] = "Model file size does not match the recorded artifact"
            except (OSError, RuntimeError) as exc:
                check["detail"] = f"Cannot inspect model file ({type(exc).__name__})"
        checks.append(check)
    present = all(check["status"] == "passed" for check in checks)
    return {
        "schema_version": 1, "parent_system": "ZoeOS", "component_type": "sub_skill",
        "scope": "recorded_model_file_presence_only", "profile": profile,
        "models_root": str(root) if root is not None else None,
        "status": "needs_validation" if present else "needs_setup",
        "checks": checks, "local_pair_present": present, "generation_ready": False,
        "not_verified": list(NOT_VERIFIED), "state_modified": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile_id", nargs="?")
    parser.add_argument("--list", action="store_true", help="List registered model profiles")
    parser.add_argument("--models-root", type=Path, help="ComfyUI models directory")
    args = parser.parse_args(argv)
    try:
        if args.list:
            if args.profile_id or args.models_root is not None:
                raise ValueError("--list cannot be combined with a profile or --models-root")
            output, code = {"profiles": list_profiles(), "generation_ready": False}, 0
        else:
            if not args.profile_id:
                raise ValueError("Provide a model profile ID or --list")
            output = inspect_profile(args.profile_id, models_root=args.models_root)
            code = 3 if output["local_pair_present"] else 2
    except (OSError, UnicodeError, ValueError, TypeError, RuntimeError) as exc:
        output, code = {"status": "blocked", "error": str(exc), "generation_ready": False}, 1
    print(json.dumps(output, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
