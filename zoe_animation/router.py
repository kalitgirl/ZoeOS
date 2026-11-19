from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from Zoeanimation.model_presets import get_model_preset
from Zoeanimation.preflight import inspect_generation_host

from .upstream import EXCLUDED_ADAPTERS, UPSTREAMS


@dataclass(frozen=True)
class HardwareProfile:
    backend: str = "unknown"
    vram_gb: float = 0.0
    ram_gb: float = 0.0
    bf16: bool = False
    fp16: bool = False
    installed_adapters: frozenset[str] = field(default_factory=frozenset)
    installed_inventory_known: bool = False
    generation_host_system: str | None = None
    generation_host_machine: str | None = None


@dataclass(frozen=True)
class GenerationRequest:
    task: str
    quality: str = "balanced"
    character_lock: bool = False
    audio: bool = False
    custom_workflow: bool = False
    preferred_adapter: str | None = None
    territory_override_confirmed: bool = False
    preferred_model: str | None = None


@dataclass(frozen=True)
class RouteCandidate:
    adapter_id: str
    score: int
    reasons: tuple[str, ...]
    model_id: str | None = None


TASK_SCORES: dict[str, dict[str, int]] = {
    "portrait_animation": {"liveportrait": 50, "comfyui": 25},
    "text_to_video": {
        "ltx2": 46,
        "wan22": 43,
        "cogvideox": 34,
        "hunyuanvideo": 33,
        "ltx_video": 31,
        "wan21": 31,
        "diffusers": 30,
        "comfyui": 25,
    },
    "image_to_video": {
        "ltx2": 48,
        "wan22": 45,
        "cogvideox": 34,
        "hunyuanvideo": 33,
        "ltx_video": 32,
        "wan21": 32,
        "diffusers": 31,
        "comfyui": 27,
    },
    "video_to_video": {
        "ltx2": 44,
        "wan22": 40,
        "ltx_video": 31,
        "wan21": 30,
        "comfyui": 34,
        "diffusers": 28,
    },
    "custom_workflow": {"comfyui": 60},
}

MIN_VRAM_HINTS = {
    "liveportrait": 4,
    "cogvideox": 8,
    "ltx_video": 8,
    "ltx2": 12,
    "wan21": 12,
    "hunyuanvideo": 14,
    "wan22": 16,
    "comfyui": 4,
    "diffusers": 4,
}


class GeneratorRouter:
    """Pure routing policy. Backends execute outside this module."""

    def candidates(self, request: GenerationRequest, hardware: HardwareProfile) -> list[RouteCandidate]:
        task = "custom_workflow" if request.custom_workflow else request.task
        preset = get_model_preset(request.preferred_model) if request.preferred_model is not None else None
        if preset is not None:
            if request.preferred_adapter is not None and request.preferred_adapter not in preset.adapter_ids:
                raise ValueError(f"Model preset {preset.preset_id!r} does not support adapter {request.preferred_adapter!r}")
            if request.task not in preset.tasks:
                return []
        base = TASK_SCORES.get(task, {})
        candidates: list[RouteCandidate] = []
        inventory_known = hardware.installed_inventory_known or bool(hardware.installed_adapters)

        host = None
        if hardware.generation_host_system is not None and hardware.generation_host_machine is not None:
            host = inspect_generation_host(hardware.generation_host_system, hardware.generation_host_machine)

        for adapter_id, task_score in base.items():
            if preset is not None and adapter_id not in preset.adapter_ids:
                continue
            if adapter_id in EXCLUDED_ADAPTERS:
                continue
            spec = UPSTREAMS.get(adapter_id)
            if spec is None or not spec.local_personal_enabled:
                continue
            if spec.requires_territory_confirmation and not request.territory_override_confirmed:
                continue
            # Only the modern Diffusers pip baseline is established as incompatible.
            # Other adapters may use separate environments; do not infer their readiness.
            if adapter_id == "diffusers" and host is not None and host["official_modern_torch_pip"] == "unsupported":
                continue
            if inventory_known and adapter_id not in hardware.installed_adapters:
                continue

            min_vram = MIN_VRAM_HINTS.get(adapter_id, 0)
            if hardware.vram_gb > 0 and hardware.vram_gb < min_vram:
                continue

            score = task_score
            reasons: list[str] = [f"task:{task}+{task_score}"]
            if preset is not None:
                reasons.append(f"model_preset:{preset.preset_id}")

            if spec.requires_territory_confirmation:
                reasons.append("territory_confirmed")
            if hardware.vram_gb >= min_vram and min_vram > 0:
                score += 20
                reasons.append("hardware_fit+20")
            elif hardware.vram_gb == 0:
                reasons.append("vram_unknown")

            if request.audio and adapter_id == "ltx2":
                score += 15
                reasons.append("audio_video+15")
            if request.character_lock and adapter_id in {"liveportrait", "ltx2", "wan22", "comfyui"}:
                score += 8
                reasons.append("character_control+8")
            if request.quality == "high" and adapter_id == "wan22":
                score += 8
                reasons.append("high_quality+8")
            if request.quality == "fast" and adapter_id == "ltx2":
                score += 8
                reasons.append("fast_path+8")
            if request.preferred_adapter == adapter_id:
                score += 100
                reasons.append("user_preference+100")

            candidates.append(RouteCandidate(adapter_id, score, tuple(reasons), preset.preset_id if preset else None))

        return sorted(candidates, key=lambda item: (-item.score, item.adapter_id))

    def select(self, request: GenerationRequest, hardware: HardwareProfile) -> RouteCandidate:
        candidates = self.candidates(request, hardware)
        if not candidates:
            raise RuntimeError(f"No compatible animation backend for task={request.task!r}")
        return candidates[0]

    def fallback_chain(self, request: GenerationRequest, hardware: HardwareProfile) -> tuple[str, ...]:
        return tuple(candidate.adapter_id for candidate in self.candidates(request, hardware))


def installed_profile(
    adapters: Iterable[str],
    *,
    backend: str = "unknown",
    vram_gb: float = 0.0,
    ram_gb: float = 0.0,
    bf16: bool = False,
    fp16: bool = False,
    generation_host_system: str | None = None,
    generation_host_machine: str | None = None,
) -> HardwareProfile:
    valid = frozenset(adapter for adapter in adapters if adapter in UPSTREAMS and adapter not in EXCLUDED_ADAPTERS)
    return HardwareProfile(
        backend=backend,
        vram_gb=vram_gb,
        ram_gb=ram_gb,
        bf16=bf16,
        fp16=fp16,
        installed_adapters=valid,
        installed_inventory_known=True,
        generation_host_system=generation_host_system,
        generation_host_machine=generation_host_machine,
    )


def local_installed_profile(
    adapters: Iterable[str],
    **kwargs: object,
) -> HardwareProfile:
    """Build a profile for the *executing* local machine, never a remote GPU.

    Remote runtimes must supply their own explicit host inventory through
    installed_profile(). This helper does not imply the backend is usable.
    """
    import platform

    if "generation_host_system" in kwargs or "generation_host_machine" in kwargs:
        raise ValueError("Use installed_profile for explicit or remote host information")
    return installed_profile(
        adapters,
        generation_host_system=platform.system(),
        generation_host_machine=platform.machine(),
        **kwargs,
    )
