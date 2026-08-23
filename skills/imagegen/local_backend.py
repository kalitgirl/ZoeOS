"""Direct, offline-capable local inference backend for Zoe ImageGen v0.6."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import importlib.util
import json
import os
from pathlib import Path
from typing import Any


class LocalBackendError(RuntimeError):
    pass


@dataclass(frozen=True)
class LocalModelConfig:
    model_path: str
    device: str = "auto"
    dtype: str = "auto"
    pipeline_class: str = "AutoPipelineForText2Image"
    local_files_only: bool = True
    ip_adapter_path: str | None = None
    ip_adapter_weight_name: str | None = None
    style_adapter_path: str | None = None
    style_adapter_weight_name: str | None = None
    controlnet_path: str | None = None
    controlnet_pipeline_class: str | None = None
    inpaint_model_path: str | None = None
    inpaint_pipeline_class: str = "AutoPipelineForInpainting"

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "LocalModelConfig":
        env = env or os.environ
        model_path = env.get("ZOEIMAGEGEN_MODEL_PATH", "").strip()
        if not model_path:
            raise LocalBackendError("ZOEIMAGEGEN_MODEL_PATH is not configured")
        return cls(
            model_path=model_path,
            device=env.get("ZOEIMAGEGEN_DEVICE", "auto").strip() or "auto",
            dtype=env.get("ZOEIMAGEGEN_DTYPE", "auto").strip() or "auto",
            pipeline_class=env.get("ZOEIMAGEGEN_PIPELINE_CLASS", "AutoPipelineForText2Image").strip() or "AutoPipelineForText2Image",
            local_files_only=env.get("ZOEIMAGEGEN_ALLOW_NETWORK", "0").strip().lower() not in {"1", "true", "yes"},
            ip_adapter_path=env.get("ZOEIMAGEGEN_IP_ADAPTER_PATH", "").strip() or None,
            ip_adapter_weight_name=env.get("ZOEIMAGEGEN_IP_ADAPTER_WEIGHT", "").strip() or None,
            style_adapter_path=env.get("ZOEIMAGEGEN_STYLE_ADAPTER_PATH", "").strip() or None,
            style_adapter_weight_name=env.get("ZOEIMAGEGEN_STYLE_ADAPTER_WEIGHT", "").strip() or None,
            controlnet_path=env.get("ZOEIMAGEGEN_CONTROLNET_PATH", "").strip() or None,
            controlnet_pipeline_class=env.get("ZOEIMAGEGEN_CONTROLNET_PIPELINE_CLASS", "").strip() or None,
            inpaint_model_path=env.get("ZOEIMAGEGEN_INPAINT_MODEL_PATH", "").strip() or None,
            inpaint_pipeline_class=env.get("ZOEIMAGEGEN_INPAINT_PIPELINE_CLASS", "AutoPipelineForInpainting").strip() or "AutoPipelineForInpainting",
        )

    def validate(self) -> Path:
        model = Path(self.model_path).expanduser().resolve()
        if not model.exists():
            raise LocalBackendError(f"local model path does not exist: {model}")
        if not model.is_dir():
            raise LocalBackendError(f"local model path must be a directory: {model}")
        for label, raw in (
            ("IP-Adapter", self.ip_adapter_path),
            ("style adapter", self.style_adapter_path),
            ("ControlNet", self.controlnet_path),
            ("inpaint model", self.inpaint_model_path),
        ):
            if raw:
                path = Path(raw).expanduser().resolve()
                if not path.exists():
                    raise LocalBackendError(f"local {label} path does not exist: {path}")
                if label in {"ControlNet", "inpaint model"} and not path.is_dir():
                    raise LocalBackendError(f"local {label} path must be a directory: {path}")
        if self.controlnet_path and not self.controlnet_pipeline_class:
            raise LocalBackendError("ZOEIMAGEGEN_CONTROLNET_PIPELINE_CLASS is required with ZOEIMAGEGEN_CONTROLNET_PATH")
        return model

    def fingerprint(self) -> str:
        payload = json.dumps(
            {
                "model_path": str(Path(self.model_path).expanduser()),
                "device": self.device,
                "dtype": self.dtype,
                "pipeline_class": self.pipeline_class,
                "local_files_only": self.local_files_only,
                "ip_adapter_path": self.ip_adapter_path,
                "ip_adapter_weight_name": self.ip_adapter_weight_name,
                "style_adapter_path": self.style_adapter_path,
                "style_adapter_weight_name": self.style_adapter_weight_name,
                "controlnet_path": self.controlnet_path,
                "controlnet_pipeline_class": self.controlnet_pipeline_class,
                "inpaint_model_path": self.inpaint_model_path,
                "inpaint_pipeline_class": self.inpaint_pipeline_class,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()


def dependency_status() -> dict[str, bool]:
    return {
        "torch": importlib.util.find_spec("torch") is not None,
        "diffusers": importlib.util.find_spec("diffusers") is not None,
        "PIL": importlib.util.find_spec("PIL") is not None,
    }


def runtime_status(config: LocalModelConfig | None = None) -> dict[str, Any]:
    deps = dependency_status()
    blockers: list[str] = []
    for key, name in (("torch", "torch"), ("diffusers", "diffusers"), ("PIL", "Pillow")):
        if not deps[key]:
            blockers.append(f"python package '{name}' is not installed")
    if config is None:
        try:
            config = LocalModelConfig.from_env()
        except LocalBackendError as exc:
            blockers.append(str(exc))
            config = None
    if config is not None:
        try:
            config.validate()
        except LocalBackendError as exc:
            blockers.append(str(exc))
    return {
        "ready": not blockers,
        "offline_by_default": True,
        "dependencies": deps,
        "model_path": config.model_path if config else None,
        "identity_conditioning_configured": bool(config and config.ip_adapter_path),
        "style_conditioning_configured": bool(config and config.style_adapter_path),
        "composition_conditioning_configured": bool(config and config.controlnet_path),
        "precision_editor_configured": bool(config and config.inpaint_model_path),
        "config_fingerprint_sha256": config.fingerprint() if config else None,
        "blockers": blockers,
    }


def _resolve_device(torch: Any, requested: str) -> str:
    if requested != "auto":
        return requested
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


def _resolve_dtype(torch: Any, requested: str, device: str) -> Any:
    mapping = {"float32": torch.float32, "float16": torch.float16, "bfloat16": torch.bfloat16}
    if requested in mapping:
        return mapping[requested]
    if requested != "auto":
        raise LocalBackendError(f"unsupported dtype: {requested}")
    return torch.float16 if device in {"cuda", "mps"} else torch.float32


def _generator(torch: Any, device: str, seed: int | None):
    if seed is None:
        return None
    generator_device = "cpu" if device == "mps" else device
    return torch.Generator(device=generator_device).manual_seed(int(seed))


def _load_ip_adapter(pipe: Any, path: str, weight_name: str | None, local_files_only: bool) -> None:
    if not hasattr(pipe, "load_ip_adapter"):
        raise LocalBackendError("selected local pipeline does not support IP-Adapter conditioning")
    kwargs: dict[str, Any] = {"local_files_only": local_files_only}
    if weight_name:
        kwargs["weight_name"] = weight_name
    pipe.load_ip_adapter(str(Path(path).expanduser().resolve()), **kwargs)


def load_pipeline(config: LocalModelConfig | None = None) -> tuple[Any, dict[str, Any]]:
    config = config or LocalModelConfig.from_env()
    model_path = config.validate()
    status = runtime_status(config)
    if not status["ready"]:
        raise LocalBackendError("local image runtime is not ready: " + "; ".join(status["blockers"]))

    import torch  # type: ignore
    import diffusers  # type: ignore

    device = _resolve_device(torch, config.device)
    dtype = _resolve_dtype(torch, config.dtype, device)
    pipeline_name = config.controlnet_pipeline_class if config.controlnet_path else config.pipeline_class
    pipeline_type = getattr(diffusers, pipeline_name, None)
    if pipeline_type is None:
        raise LocalBackendError(f"diffusers has no pipeline class named {pipeline_name}")

    try:
        kwargs: dict[str, Any] = {"torch_dtype": dtype, "local_files_only": config.local_files_only}
        if config.controlnet_path:
            controlnet_type = getattr(diffusers, "ControlNetModel", None)
            if controlnet_type is None:
                raise LocalBackendError("installed diffusers has no ControlNetModel")
            kwargs["controlnet"] = controlnet_type.from_pretrained(
                str(Path(config.controlnet_path).expanduser().resolve()),
                torch_dtype=dtype,
                local_files_only=config.local_files_only,
            )
        pipe = pipeline_type.from_pretrained(str(model_path), **kwargs).to(device)
        if config.ip_adapter_path:
            _load_ip_adapter(pipe, config.ip_adapter_path, config.ip_adapter_weight_name, config.local_files_only)
        if config.style_adapter_path:
            _load_ip_adapter(pipe, config.style_adapter_path, config.style_adapter_weight_name, config.local_files_only)
    except LocalBackendError:
        raise
    except Exception as exc:
        raise LocalBackendError(f"failed to load local image model: {exc}") from exc

    return pipe, {
        "device": device,
        "dtype": str(dtype),
        "pipeline_class": pipeline_name,
        "model_path": str(model_path),
        "offline": config.local_files_only,
        "identity_conditioning": bool(config.ip_adapter_path),
        "style_conditioning": bool(config.style_adapter_path),
        "composition_conditioning": bool(config.controlnet_path),
        "config_fingerprint_sha256": config.fingerprint(),
    }


def load_inpaint_pipeline(config: LocalModelConfig | None = None) -> tuple[Any, dict[str, Any]]:
    config = config or LocalModelConfig.from_env()
    config.validate()
    if not config.inpaint_model_path:
        raise LocalBackendError("ZOEIMAGEGEN_INPAINT_MODEL_PATH is not configured")

    import torch  # type: ignore
    import diffusers  # type: ignore

    device = _resolve_device(torch, config.device)
    dtype = _resolve_dtype(torch, config.dtype, device)
    pipeline_type = getattr(diffusers, config.inpaint_pipeline_class, None)
    if pipeline_type is None:
        raise LocalBackendError(f"diffusers has no pipeline class named {config.inpaint_pipeline_class}")
    model_path = Path(config.inpaint_model_path).expanduser().resolve()
    try:
        pipe = pipeline_type.from_pretrained(
            str(model_path),
            torch_dtype=dtype,
            local_files_only=config.local_files_only,
        ).to(device)
    except Exception as exc:
        raise LocalBackendError(f"failed to load local inpaint model: {exc}") from exc
    return pipe, {
        "device": device,
        "dtype": str(dtype),
        "pipeline_class": config.inpaint_pipeline_class,
        "model_path": str(model_path),
        "offline": config.local_files_only,
        "config_fingerprint_sha256": config.fingerprint(),
    }


def _open_rgb(source: str):
    from PIL import Image  # type: ignore
    try:
        return Image.open(source).convert("RGB")
    except Exception as exc:
        raise LocalBackendError(f"failed to load reference image: {exc}") from exc


def generate_text_to_image(
    prompt: str,
    *,
    width: int = 1024,
    height: int = 1024,
    negative_prompt: str | None = None,
    seed: int | None = None,
    count: int = 1,
    identity_references: list[dict[str, Any]] | None = None,
    style_references: list[dict[str, Any]] | None = None,
    composition_reference: dict[str, Any] | None = None,
    config: LocalModelConfig | None = None,
) -> dict[str, Any]:
    prompt = prompt.strip()
    if not prompt:
        raise LocalBackendError("prompt must not be empty")
    identity_references = list(identity_references or [])
    style_references = list(style_references or [])
    config = config or LocalModelConfig.from_env()
    if identity_references and not config.ip_adapter_path:
        raise LocalBackendError("identity reference requested but no local IP-Adapter is configured")
    if style_references and not config.style_adapter_path:
        raise LocalBackendError("style reference requested but no local style adapter is configured")
    if composition_reference and not config.controlnet_path:
        raise LocalBackendError("composition reference requested but no local ControlNet is configured")

    pipe, metadata = load_pipeline(config)
    import torch  # type: ignore

    generator = _generator(torch, metadata["device"], seed)
    kwargs: dict[str, Any] = {
        "prompt": prompt,
        "width": int(width),
        "height": int(height),
        "num_images_per_prompt": int(count),
    }
    if negative_prompt:
        kwargs["negative_prompt"] = negative_prompt
    if generator is not None:
        kwargs["generator"] = generator

    adapter_images: list[Any] = []
    adapter_scales: list[float] = []
    identity_meta: list[dict[str, Any]] = []
    style_meta: list[dict[str, Any]] = []
    for ref in identity_references:
        adapter_images.append(_open_rgb(str(ref["source"])))
        scale = float(ref.get("fusion_weight", ref.get("strength", 1.0)))
        adapter_scales.append(scale)
        identity_meta.append({"source": ref["source"], "fusion_weight": scale, "method": "ip_adapter"})
    for ref in style_references:
        adapter_images.append(_open_rgb(str(ref["source"])))
        scale = float(ref.get("fusion_weight", ref.get("strength", 1.0)))
        adapter_scales.append(scale)
        style_meta.append({"source": ref["source"], "fusion_weight": scale, "method": "style_ip_adapter"})
    if adapter_images:
        if hasattr(pipe, "set_ip_adapter_scale"):
            pipe.set_ip_adapter_scale(adapter_scales if len(adapter_scales) > 1 else adapter_scales[0])
        kwargs["ip_adapter_image"] = adapter_images if len(adapter_images) > 1 else adapter_images[0]

    composition_meta = None
    if composition_reference:
        kwargs["image"] = _open_rgb(str(composition_reference["source"]))
        kwargs["controlnet_conditioning_scale"] = float(composition_reference.get("strength", 1.0))
        composition_meta = {
            "source": composition_reference["source"],
            "strength": float(composition_reference.get("strength", 1.0)),
            "method": "controlnet",
        }

    try:
        result = pipe(**kwargs)
    except Exception as exc:
        raise LocalBackendError(f"local image generation failed: {exc}") from exc
    images = list(getattr(result, "images", []) or [])
    if not images:
        raise LocalBackendError("local image pipeline returned no images")
    return {
        "ok": True,
        "images": images,
        "backend": "local_diffusers",
        "seed": seed,
        "identity_conditioning": identity_meta,
        "style_conditioning": style_meta,
        "composition_conditioning": composition_meta,
        "runtime": metadata,
    }


def inpaint_image(
    prompt: str,
    *,
    source_image: str,
    mask_image: str,
    negative_prompt: str | None = None,
    seed: int | None = None,
    count: int = 1,
    config: LocalModelConfig | None = None,
) -> dict[str, Any]:
    from .precision_editor import PrecisionEditError, load_inpaint_inputs

    try:
        source, mask, edit_meta = load_inpaint_inputs(source_image, mask_image)
    except PrecisionEditError as exc:
        raise LocalBackendError(str(exc)) from exc
    pipe, runtime = load_inpaint_pipeline(config)
    import torch  # type: ignore

    kwargs: dict[str, Any] = {
        "prompt": prompt.strip(),
        "image": source,
        "mask_image": mask,
        "num_images_per_prompt": int(count),
    }
    if not kwargs["prompt"]:
        raise LocalBackendError("prompt must not be empty")
    if negative_prompt:
        kwargs["negative_prompt"] = negative_prompt
    generator = _generator(torch, runtime["device"], seed)
    if generator is not None:
        kwargs["generator"] = generator
    try:
        result = pipe(**kwargs)
    except Exception as exc:
        raise LocalBackendError(f"local inpaint failed: {exc}") from exc
    images = list(getattr(result, "images", []) or [])
    if not images:
        raise LocalBackendError("local inpaint pipeline returned no images")
    return {
        "ok": True,
        "images": images,
        "backend": "local_diffusers_inpaint",
        "mode": "inpaint",
        "seed": seed,
        "edit": edit_meta,
        "runtime": runtime,
    }


def outpaint_image(
    prompt: str,
    *,
    source_image: str,
    target_width: int,
    target_height: int,
    negative_prompt: str | None = None,
    seed: int | None = None,
    count: int = 1,
    config: LocalModelConfig | None = None,
) -> dict[str, Any]:
    from .precision_editor import PrecisionEditError, prepare_outpaint_canvas

    try:
        canvas, mask, edit_meta = prepare_outpaint_canvas(source_image, target_width, target_height)
    except PrecisionEditError as exc:
        raise LocalBackendError(str(exc)) from exc
    pipe, runtime = load_inpaint_pipeline(config)
    import torch  # type: ignore

    kwargs: dict[str, Any] = {
        "prompt": prompt.strip(),
        "image": canvas,
        "mask_image": mask,
        "width": int(target_width),
        "height": int(target_height),
        "num_images_per_prompt": int(count),
    }
    if not kwargs["prompt"]:
        raise LocalBackendError("prompt must not be empty")
    if negative_prompt:
        kwargs["negative_prompt"] = negative_prompt
    generator = _generator(torch, runtime["device"], seed)
    if generator is not None:
        kwargs["generator"] = generator
    try:
        result = pipe(**kwargs)
    except Exception as exc:
        raise LocalBackendError(f"local outpaint failed: {exc}") from exc
    images = list(getattr(result, "images", []) or [])
    if not images:
        raise LocalBackendError("local outpaint pipeline returned no images")
    return {
        "ok": True,
        "images": images,
        "backend": "local_diffusers_inpaint",
        "mode": "outpaint",
        "seed": seed,
        "edit": edit_meta,
        "runtime": runtime,
    }
