"""Pure-stdlib request contract and plan builder for Wan-Animate-2.

No Diffusers/Torch import, network access, checkpoint download, or generation
occurs here. The executor is a separate future milestone.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

MODEL_IDS = {
    "base": "Wan-AI/Wan2.2-Animate-2-14B-Diffusers",
    "distilled": "Wan-AI/Wan2.2-Animate-2-14B-Distilled-Diffusers",
}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm"}


@dataclass(frozen=True)
class WanAnimate2Request:
    reference_image: Path
    driving_video: Path
    prompt: str
    preset: str = "distilled"
    width: int = 640
    height: int = 800
    fps: int = 24
    segment_frame_length: int = 81
    num_inference_steps: int | None = None


@dataclass(frozen=True)
class WanAnimate2Plan:
    schema_version: int
    adapter_id: str
    preset: str
    model_id: str
    reference_image: str
    driving_video: str
    prompt: str
    width: int
    height: int
    fps: int
    segment_frame_length: int
    num_inference_steps: int
    guidance_scale: float
    status: str
    generation_ready: bool
    state_modified: bool
    validation_required: tuple[str, ...]


def _local_file(value: Path, field: str, suffixes: set[str]) -> Path:
    if not isinstance(value, Path):
        raise ValueError(f"{field} must be a pathlib.Path")
    path = value.expanduser()
    if not path.is_absolute():
        raise ValueError(f"{field} must be an absolute local path")
    if path.suffix.lower() not in suffixes:
        raise ValueError(f"{field} has an unsupported file extension")
    if not path.is_file():
        raise ValueError(f"{field} must point to an existing file")
    return path.resolve(strict=True)


def prepare_request(request: WanAnimate2Request) -> WanAnimate2Plan:
    """Validate a request and return a non-executable, reviewable generation plan."""
    if not isinstance(request, WanAnimate2Request):
        raise ValueError("request must be WanAnimate2Request")
    if request.preset not in MODEL_IDS:
        raise ValueError("preset must be 'base' or 'distilled'")
    if not isinstance(request.prompt, str) or not request.prompt.strip():
        raise ValueError("prompt must be a nonempty string")
    for field, value, maximum in (
        ("width", request.width, 2048),
        ("height", request.height, 2048),
        ("fps", request.fps, 60),
        ("segment_frame_length", request.segment_frame_length, 241),
    ):
        if type(value) is not int or not 0 < value <= maximum:
            raise ValueError(f"{field} must be an integer in range 1..{maximum}")
    if request.segment_frame_length < 5 or (request.segment_frame_length - 1) % 4 != 0:
        raise ValueError("segment_frame_length must follow the model's 4k+1 frame convention")
    steps = request.num_inference_steps
    if steps is None:
        steps = 10 if request.preset == "distilled" else 40
    if type(steps) is not int or not 1 <= steps <= 100:
        raise ValueError("num_inference_steps must be an integer in range 1..100")
    guidance = 1.0 if request.preset == "distilled" else 5.0

    image = _local_file(request.reference_image, "reference_image", IMAGE_SUFFIXES)
    video = _local_file(request.driving_video, "driving_video", VIDEO_SUFFIXES)
    return WanAnimate2Plan(
        schema_version=1,
        adapter_id="wan_animate_2",
        preset=request.preset,
        model_id=MODEL_IDS[request.preset],
        reference_image=str(image),
        driving_video=str(video),
        prompt=request.prompt.strip(),
        width=request.width,
        height=request.height,
        fps=request.fps,
        segment_frame_length=request.segment_frame_length,
        num_inference_steps=steps,
        guidance_scale=guidance,
        status="needs_validation",
        generation_ready=False,
        state_modified=False,
        validation_required=(
            "Check the selected host's Python, Diffusers, Torch, CUDA and attention-kernel compatibility.",
            "Check model weights and component pairing from the official model repository.",
            "Check GPU/VRAM and offload plan before loading the model.",
            "Run a small real generation, decode the resulting video, and assess temporal and identity quality.",
        ),
    )
