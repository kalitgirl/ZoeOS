"""Zoe ImageGen v1 local reference-conditioned inpaint runtime.

This editor adds multi-reference identity/style conditioning and optional
composition ControlNet conditioning without changing the v0.x compatibility
backend. It fails closed when the installed Diffusers runtime cannot honour the
requested named adapters or ControlNet-inpaint pipeline.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
from typing import Any


class V1EditorError(RuntimeError):
    pass


@dataclass(frozen=True)
class V1EditorConfig:
    inpaint_model_path: str
    inpaint_pipeline_class: str = "AutoPipelineForInpainting"
    identity_adapter_path: str | None = None
    identity_adapter_weight: str | None = None
    style_adapter_path: str | None = None
    style_adapter_weight: str | None = None
    controlnet_path: str | None = None
    controlnet_pipeline_class: str | None = None
    device: str = "auto"
    dtype: str = "auto"
    local_files_only: bool = True

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "V1EditorConfig":
        env = env or os.environ
        model = env.get("ZOEIMAGEGEN_INPAINT_MODEL_PATH", "").strip()
        if not model:
            raise V1EditorError("ZOEIMAGEGEN_INPAINT_MODEL_PATH is not configured")
        return cls(
            inpaint_model_path=model,
            inpaint_pipeline_class=env.get("ZOEIMAGEGEN_INPAINT_PIPELINE_CLASS", "AutoPipelineForInpainting").strip() or "AutoPipelineForInpainting",
            identity_adapter_path=env.get("ZOEIMAGEGEN_INPAINT_IP_ADAPTER_PATH", "").strip() or None,
            identity_adapter_weight=env.get("ZOEIMAGEGEN_INPAINT_IP_ADAPTER_WEIGHT", "").strip() or None,
            style_adapter_path=env.get("ZOEIMAGEGEN_INPAINT_STYLE_ADAPTER_PATH", "").strip() or None,
            style_adapter_weight=env.get("ZOEIMAGEGEN_INPAINT_STYLE_ADAPTER_WEIGHT", "").strip() or None,
            controlnet_path=env.get("ZOEIMAGEGEN_INPAINT_CONTROLNET_PATH", "").strip() or None,
            controlnet_pipeline_class=env.get("ZOEIMAGEGEN_INPAINT_CONTROLNET_PIPELINE_CLASS", "").strip() or None,
            device=env.get("ZOEIMAGEGEN_DEVICE", "auto").strip() or "auto",
            dtype=env.get("ZOEIMAGEGEN_DTYPE", "auto").strip() or "auto",
            local_files_only=env.get("ZOEIMAGEGEN_ALLOW_NETWORK", "0").strip().lower() not in {"1", "true", "yes"},
        )

    def validate(self) -> None:
        for label, raw, directory in (
            ("inpaint model", self.inpaint_model_path, True),
            ("identity adapter", self.identity_adapter_path, False),
            ("style adapter", self.style_adapter_path, False),
            ("inpaint ControlNet", self.controlnet_path, True),
        ):
            if not raw:
                continue
            path = Path(raw).expanduser().resolve()
            if not path.exists():
                raise V1EditorError(f"local {label} path does not exist: {path}")
            if directory and not path.is_dir():
                raise V1EditorError(f"local {label} path must be a directory: {path}")
        if self.controlnet_path and not self.controlnet_pipeline_class:
            raise V1EditorError("ZOEIMAGEGEN_INPAINT_CONTROLNET_PIPELINE_CLASS is required with ZOEIMAGEGEN_INPAINT_CONTROLNET_PATH")


def _device(torch: Any, requested: str) -> str:
    if requested != "auto":
        return requested
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


def _dtype(torch: Any, requested: str, device: str):
    if requested == "float32": return torch.float32
    if requested == "float16": return torch.float16
    if requested == "bfloat16": return torch.bfloat16
    if requested != "auto": raise V1EditorError(f"unsupported dtype: {requested}")
    return torch.float16 if device in {"cuda", "mps"} else torch.float32


def _load_rgb(source: str):
    from PIL import Image  # type: ignore
    path = Path(str(source)).expanduser().resolve()
    if not path.exists() or not path.is_file():
        raise V1EditorError(f"reference image does not exist: {path}")
    try:
        return Image.open(path).convert("RGB")
    except Exception as exc:
        raise V1EditorError(f"failed to decode reference image: {exc}") from exc


def _load_adapter(pipe: Any, path: str, weight: str | None, name: str, offline: bool) -> None:
    if not hasattr(pipe, "load_ip_adapter"):
        raise V1EditorError("selected inpaint pipeline does not support IP-Adapter")
    kwargs: dict[str, Any] = {"adapter_name": name, "local_files_only": offline}
    if weight:
        kwargs["weight_name"] = weight
    try:
        pipe.load_ip_adapter(str(Path(path).expanduser().resolve()), **kwargs)
    except TypeError as exc:
        raise V1EditorError("installed Diffusers runtime does not support named multi-reference adapters required by v1.0") from exc
    except Exception as exc:
        raise V1EditorError(f"failed to load local editor adapter: {exc}") from exc


def load_v1_editor(config: V1EditorConfig | None = None):
    config = config or V1EditorConfig.from_env()
    config.validate()
    import torch  # type: ignore
    import diffusers  # type: ignore
    device = _device(torch, config.device)
    dtype = _dtype(torch, config.dtype, device)
    pipeline_name = config.controlnet_pipeline_class if config.controlnet_path else config.inpaint_pipeline_class
    pipeline_type = getattr(diffusers, pipeline_name, None)
    if pipeline_type is None:
        raise V1EditorError(f"diffusers has no pipeline class named {pipeline_name}")
    kwargs: dict[str, Any] = {"torch_dtype": dtype, "local_files_only": config.local_files_only}
    if config.controlnet_path:
        control_type = getattr(diffusers, "ControlNetModel", None)
        if control_type is None:
            raise V1EditorError("installed diffusers has no ControlNetModel")
        kwargs["controlnet"] = control_type.from_pretrained(
            str(Path(config.controlnet_path).expanduser().resolve()),
            torch_dtype=dtype,
            local_files_only=config.local_files_only,
        )
    try:
        pipe = pipeline_type.from_pretrained(str(Path(config.inpaint_model_path).expanduser().resolve()), **kwargs).to(device)
    except Exception as exc:
        raise V1EditorError(f"failed to load v1 local inpaint pipeline: {exc}") from exc
    runtime = {"device": device, "dtype": str(dtype), "pipeline_class": pipeline_name, "offline": config.local_files_only}
    return pipe, runtime


def _reference_entries(refs: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    ordered = sorted(refs, key=lambda r: (-float(r.get("fusion_weight", r.get("strength", 1.0))), int(r.get("index", 0)), str(r.get("source", ""))))
    return [dict(r) | {"kind": kind} for r in ordered]


def inpaint_with_references(
    prompt: str,
    *,
    source_image: str,
    mask_image: str,
    identity_references: list[dict[str, Any]] | None = None,
    style_references: list[dict[str, Any]] | None = None,
    composition_reference: dict[str, Any] | None = None,
    negative_prompt: str | None = None,
    seed: int | None = None,
    count: int = 1,
    feather_radius: float = 8.0,
    dilate_radius: int = 6,
    config: V1EditorConfig | None = None,
) -> dict[str, Any]:
    from .precision_editor import PrecisionEditError, load_inpaint_inputs

    config = config or V1EditorConfig.from_env()
    identity = _reference_entries(list(identity_references or []), "identity")
    style = _reference_entries(list(style_references or []), "style")
    if identity and not config.identity_adapter_path:
        raise V1EditorError("multi-reference identity edit requested but no local inpaint identity adapter is configured")
    if style and not config.style_adapter_path:
        raise V1EditorError("multi-reference style edit requested but no local inpaint style adapter is configured")
    if composition_reference and not config.controlnet_path:
        raise V1EditorError("composition-conditioned edit requested but no local inpaint ControlNet is configured")
    try:
        source, mask, edit_meta = load_inpaint_inputs(source_image, mask_image, feather_radius=feather_radius, dilate_radius=dilate_radius)
    except PrecisionEditError as exc:
        raise V1EditorError(str(exc)) from exc

    pipe, runtime = load_v1_editor(config)
    adapter_images: list[Any] = []
    adapter_scales: list[float] = []
    adapter_names: list[str] = []
    for prefix, refs, path, weight in (
        ("identity", identity, config.identity_adapter_path, config.identity_adapter_weight),
        ("style", style, config.style_adapter_path, config.style_adapter_weight),
    ):
        for idx, ref in enumerate(refs):
            name = f"v1_{prefix}_{idx}"
            _load_adapter(pipe, str(path), weight, name, config.local_files_only)
            adapter_names.append(name)
            adapter_images.append(_load_rgb(str(ref["source"])))
            adapter_scales.append(float(ref.get("fusion_weight", ref.get("strength", 1.0))))
    if adapter_images:
        if not hasattr(pipe, "set_ip_adapter_scale"):
            raise V1EditorError("selected inpaint pipeline cannot set named adapter scales")
        try:
            pipe.set_ip_adapter_scale(adapter_scales)
        except Exception as exc:
            raise V1EditorError(f"runtime rejected multi-reference adapter scales: {exc}") from exc

    import torch  # type: ignore
    generator = None
    if seed is not None:
        gen_device = "cpu" if runtime["device"] == "mps" else runtime["device"]
        generator = torch.Generator(device=gen_device).manual_seed(int(seed))
    kwargs: dict[str, Any] = {"prompt": str(prompt).strip(), "image": source, "mask_image": mask, "num_images_per_prompt": int(count)}
    if not kwargs["prompt"]:
        raise V1EditorError("edit prompt must not be empty")
    if negative_prompt: kwargs["negative_prompt"] = negative_prompt
    if generator is not None: kwargs["generator"] = generator
    if adapter_images: kwargs["ip_adapter_image"] = adapter_images
    if composition_reference:
        kwargs["control_image"] = _load_rgb(str(composition_reference["source"]))
        kwargs["controlnet_conditioning_scale"] = float(composition_reference.get("strength", 1.0))
    try:
        result = pipe(**kwargs)
    except Exception as exc:
        raise V1EditorError(f"v1 local precision edit failed: {exc}") from exc
    images = list(getattr(result, "images", []) or [])
    if not images:
        raise V1EditorError("v1 local precision editor returned no images")
    provenance = {
        "schema": "zoeos.imagegen.v1-editor.v1",
        "identity_reference_count": len(identity),
        "style_reference_count": len(style),
        "composition_reference_used": bool(composition_reference),
        "adapter_names": adapter_names,
        "adapter_scales": adapter_scales,
        "offline": config.local_files_only,
        "edit_input": edit_meta,
        "runtime": runtime,
    }
    canonical = json.dumps(provenance, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    provenance["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return {"ok": True, "images": images, "backend": "zoe_v1_multi_reference_inpaint", "provenance": provenance}


def v1_editor_status(env: dict[str, str] | None = None) -> dict[str, Any]:
    try:
        config = V1EditorConfig.from_env(env)
        config.validate()
        blockers: list[str] = []
    except V1EditorError as exc:
        return {"ready": False, "blockers": [str(exc)], "multi_reference": False, "composition_conditioning": False}
    return {
        "ready": True,
        "blockers": blockers,
        "multi_reference": bool(config.identity_adapter_path or config.style_adapter_path),
        "composition_conditioning": bool(config.controlnet_path and config.controlnet_pipeline_class),
        "offline_by_default": config.local_files_only,
    }
