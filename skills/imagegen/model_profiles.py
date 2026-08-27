"""Locked local model profiles for Zoe ImageGen v1.0.

Profiles describe supported local model families and their expected Diffusers
interfaces. They never download weights: every executable profile must resolve
to an existing local directory supplied by the owner.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
from typing import Any


class ModelProfileError(ValueError):
    pass


@dataclass(frozen=True)
class ModelProfile:
    profile_id: str
    family: str
    purpose: str
    upstream_id: str
    pipeline_class: str
    license_id: str
    local_path_env: str
    capabilities: tuple[str, ...]
    preferred: bool = False
    notes: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "family": self.family,
            "purpose": self.purpose,
            "upstream_id": self.upstream_id,
            "pipeline_class": self.pipeline_class,
            "license_id": self.license_id,
            "local_path_env": self.local_path_env,
            "capabilities": list(self.capabilities),
            "preferred": self.preferred,
            "notes": self.notes,
        }


PROFILES: dict[str, ModelProfile] = {
    "qwen-image": ModelProfile(
        profile_id="qwen-image",
        family="Qwen-Image",
        purpose="generation",
        upstream_id="Qwen/Qwen-Image",
        pipeline_class="QwenImagePipeline",
        license_id="Apache-2.0",
        local_path_env="ZOEIMAGEGEN_QWEN_IMAGE_PATH",
        capabilities=("generate", "typography", "prompt_adherence", "high_resolution"),
        preferred=True,
        notes="Preferred v1.0 generation profile; local weights only.",
    ),
    "qwen-image-edit": ModelProfile(
        profile_id="qwen-image-edit",
        family="Qwen-Image",
        purpose="semantic_edit",
        upstream_id="Qwen/Qwen-Image-Edit",
        pipeline_class="QwenImageEditPipeline",
        license_id="Apache-2.0",
        local_path_env="ZOEIMAGEGEN_QWEN_IMAGE_EDIT_PATH",
        capabilities=("edit", "semantic_edit", "appearance_edit", "text_edit", "style_transfer"),
        preferred=True,
        notes="Preferred v1.0 semantic editing profile; local weights only.",
    ),
    "sd35-large-compat": ModelProfile(
        profile_id="sd35-large-compat",
        family="Stable Diffusion 3.5",
        purpose="generation_compatibility",
        upstream_id="stabilityai/stable-diffusion-3.5-large",
        pipeline_class="StableDiffusion3Pipeline",
        license_id="Stability-AI-Community",
        local_path_env="ZOEIMAGEGEN_SD35_LARGE_PATH",
        capabilities=("generate", "prompt_adherence"),
        preferred=False,
        notes="Compatibility profile; licence terms must be accepted separately.",
    ),
}


def list_profiles() -> list[dict[str, Any]]:
    return [PROFILES[key].as_dict() for key in sorted(PROFILES)]


def get_profile(profile_id: str) -> ModelProfile:
    key = str(profile_id or "").strip().lower()
    if key not in PROFILES:
        raise ModelProfileError(f"unknown Zoe ImageGen model profile: {key}")
    return PROFILES[key]


def profile_status(profile_id: str, env: dict[str, str] | None = None) -> dict[str, Any]:
    env = env or os.environ
    profile = get_profile(profile_id)
    raw = env.get(profile.local_path_env, "").strip()
    blockers: list[str] = []
    path = None
    if not raw:
        blockers.append(f"{profile.local_path_env} is not configured")
    else:
        resolved = Path(raw).expanduser().resolve()
        path = str(resolved)
        if not resolved.exists():
            blockers.append(f"local model path does not exist: {resolved}")
        elif not resolved.is_dir():
            blockers.append(f"local model path must be a directory: {resolved}")
    payload = {
        "schema": "zoeos.imagegen.model-profile-status.v1",
        "profile": profile.as_dict(),
        "path": path,
        "ready": not blockers,
        "offline_required": True,
        "weights_bundled": False,
        "automatic_download": False,
        "blockers": blockers,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def preferred_stack_status(env: dict[str, str] | None = None) -> dict[str, Any]:
    generation = profile_status("qwen-image", env)
    editing = profile_status("qwen-image-edit", env)
    payload = {
        "schema": "zoeos.imagegen.preferred-stack.v1",
        "generation": generation,
        "editing": editing,
        "ready": bool(generation["ready"] and editing["ready"]),
        "zero_mandatory_external_apis": True,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload
