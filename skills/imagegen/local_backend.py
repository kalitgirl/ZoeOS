"""Direct, offline-capable local inference backend for Zoe ImageGen.

This module talks to model weights on local disk rather than a hosted API or
HTTP inference service. Heavy ML dependencies are imported lazily so ZoeOS and
CI can validate orchestration on machines without a GPU.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import importlib
import json
import os
from pathlib import Path
from typing import Any


class LocalBackendError(RuntimeError):
    """Raised when local inference cannot start or complete truthfully."""


@dataclass(frozen=True)
class LocalModelConfig:
    model_path: str
    device: str = "auto"
    dtype: str = "auto"
    pipeline_class: str = "AutoPipelineForText2Image"
    local_files_only: bool = True
    ip_adapter_path: str | None = None
    ip_adapter_weight_name: str | None = None

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "LocalModelConfig":
        env = env or os.environ
        model_path = env.get("ZOEIMAGEGEN_MODEL_PATH", "").strip()
        if not model_path:
            raise LocalBackendError("ZOEIMAGEGEN_MODEL_PATH is not configured")
        adapter = env.get("ZOEIMAGEGEN_IP_ADAPTER_PATH", "").strip() or None
        weight = env.get("ZOEIMAGEGEN_IP_ADAPTER_WEIGHT", "").strip() or None
        return cls(
            model_path=model_path,
            device=env.get("ZOEIMAGEGEN_DEVICE", "auto").strip() or "auto",
            dtype=env.get("ZOEIMAGEGEN_DTYPE", "auto").strip() or "auto",
            pipeline_class=env.get(
                "ZOEIMAGEGEN_PIPELINE_CLASS", "AutoPipelineForText2Image"
            ).strip() or "AutoPipelineForText2Image",
            local_files_only=env.get("ZOEIMAGEGEN_ALLOW_NETWORK", "0").strip().lower() not in {"1", "true", "yes"},
            ip_adapter_path=adapter,
            ip_adapter_weight_name=weight,
        )

    def validate(self) -> Path:
        path = Path(self.model_path).expanduser().resolve()
        if not path.exists():
            raise LocalBackendError(f"local model path does not exist: {path}")
        if not path.is_dir():
            raise LocalBackendError(f"local model path must be a directory: {path}")
        if self.ip_adapter_path:
            adapter = Path(self.ip_adapter_path).expanduser().resolve()
            if not adapter.exists():
                raise LocalBackendError(f"local IP-Adapter path does not exist: {adapter}")
        return path

    def fingerprint(self) -> str:
        payload = json.dumps(
            {
                "model_path": str(Path(self.model_path).expanduser()),
                "device": self.device,
                "dtype": self.dtype,
                "pipeline_class": self.pipeline_class,
                "local_files_only": self.local_files_only,
                "ip_adapter_path": str(Path(self.ip_adapter_path).expanduser()) if self.ip_adapter_path else None,
                "ip_adapter_weight_name": self.ip_adapter_weight_name,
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
    if not deps["torch"]:
        blockers.append("python package 'torch' is not installed")
    if not deps["diffusers"]:
        blockers.append("python package 'diffusers' is not installed")
    if not deps["PIL"]:
        blockers.append("python package 'Pillow' is not installed")

    if config is None:
        try:
            config = LocalModelConfig.from_env()
        except LocalBackendError as exc:
            blockers.append(str(exc))
            config = None

    model_path = None
    identity_conditioning = False
    if config is not None:
        model_path = str(Path(config.model_path).expanduser())
        identity_conditioning = bool(config.ip_adapter_path)
        try:
            config.validate()
        except LocalBackendError as exc:
            blockers.append(str(exc))

    return {
        "ready": not blockers,
        "offline_by_default": True,
        "dependencies": deps,
        "model_path": model_path,
        "identity_conditioning_configured": identity_conditioning,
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
    mapping = {
        "float32": torch.float32,
        "float16": torch.float16,
        "bfloat16": torch.bfloat16,
    }
    if requested in mapping:
        return mapping[requested]
    if requested != "auto":
        raise LocalBackendError(f"unsupported dtype: {requested}")
    if device in {"cuda", "mps"}:
        return torch.float16
    return torch.float32


def load_pipeline(config: LocalModelConfig | None = None) -> tuple[Any, dict[str, Any]]:
    config = config or LocalModelConfig.from_env()
    model_path = config.validate()
    status = runtime_status(config)
    if not status["ready"]:
        raise LocalBackendError("local image runtime is not ready: " + "; ".join(status["blockers"]))

    import torch  # type: ignore
    import diffusers  # type: ignore

    pipeline_type = getattr(diffusers, config.pipeline_class, None)
    if pipeline_type is None:
        raise LocalBackendError(f"diffusers has no pipeline class named {config.pipeline_class}")

    device = _resolve_device(torch, config.device)
    dtype = _resolve_dtype(torch, config.dtype, device)
    try:
        pipe = pipeline_type.from_pretrained(
            str(model_path), torch_dtype=dtype, local_files_only=config.local_files_only
        )
        pipe = pipe.to(device)
        if config.ip_adapter_path:
            if not hasattr(pipe, "load_ip_adapter"):
                raise LocalBackendError("selected local pipeline does not support IP-Adapter identity conditioning")
            kwargs: dict[str, Any] = {"local_files_only": config.local_files_only}
            if config.ip_adapter_weight_name:
                kwargs["weight_name"] = config.ip_adapter_weight_name
            pipe.load_ip_adapter(str(Path(config.ip_adapter_path).expanduser().resolve()), **kwargs)
    except LocalBackendError:
        raise
    except Exception as exc:
        raise LocalBackendError(f"failed to load local image model: {exc}") from exc

    metadata = {
        "device": device,
        "dtype": str(dtype),
        "pipeline_class": config.pipeline_class,
        "model_path": str(model_path),
        "offline": config.local_files_only,
        "identity_conditioning": bool(config.ip_adapter_path),
        "config_fingerprint_sha256": config.fingerprint(),
    }
    return pipe, metadata


def generate_text_to_image(
    prompt: str,
    *,
    width: int = 1024,
    height: int = 1024,
    negative_prompt: str | None = None,
    seed: int | None = None,
    count: int = 1,
    identity_reference: dict[str, Any] | None = None,
    config: LocalModelConfig | None = None,
) -> dict[str, Any]:
    prompt = prompt.strip()
    if not prompt:
        raise LocalBackendError("prompt must not be empty")

    config = config or LocalModelConfig.from_env()
    if identity_reference and not config.ip_adapter_path:
        raise LocalBackendError("identity reference requested but no local IP-Adapter is configured")

    pipe, metadata = load_pipeline(config)
    import torch  # type: ignore

    device = metadata["device"]
    generator = None
    if seed is not None:
        generator_device = "cpu" if device == "mps" else device
        generator = torch.Generator(device=generator_device).manual_seed(int(seed))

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

    identity_meta = None
    if identity_reference:
        from PIL import Image  # type: ignore

        source = str(identity_reference["source"])
        strength = float(identity_reference.get("strength", 1.0))
        try:
            ref_image = Image.open(source).convert("RGB")
        except Exception as exc:
            raise LocalBackendError(f"failed to load identity reference image: {exc}") from exc
        if hasattr(pipe, "set_ip_adapter_scale"):
            pipe.set_ip_adapter_scale(strength)
        kwargs["ip_adapter_image"] = ref_image
        identity_meta = {"source": source, "strength": strength, "method": "ip_adapter"}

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
        "runtime": metadata,
    }
