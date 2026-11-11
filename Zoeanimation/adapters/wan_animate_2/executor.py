"""Explicit, local-cache-only Wan-Animate-2 execution boundary.

This module is deliberately not wired into ZoeOS routing. A host integration must
call execute_plan() with confirm_model_load=True after its own preflight/consent.
"""
from __future__ import annotations

from pathlib import Path
import tempfile
from typing import Any

from .request import MODEL_IDS, WanAnimate2Plan
from .artifact_validation import validate_video_artifact
from .motion_validation import inspect_frame_variation


def execute_plan(
    plan: WanAnimate2Plan,
    output_path: Path,
    *,
    device: str = "cuda",
    confirm_model_load: bool = False,
) -> Path:
    """Run a planned generation using only model files already present locally.

    No automatic download is allowed. Heavy model loading requires explicit
    confirmation. A hardware-specific smoke render remains a required validation.
    """
    if not confirm_model_load:
        raise RuntimeError("model loading requires explicit confirm_model_load=True")
    if plan.generation_ready or plan.state_modified:
        raise ValueError("plan must be a review-only plan, not a promoted/modified state")
    if plan.adapter_id != "wan_animate_2" or plan.preset not in MODEL_IDS:
        raise ValueError("unrecognized Wan-Animate-2 plan")
    if plan.model_id != MODEL_IDS[plan.preset]:
        raise ValueError("model ID does not match the selected preset")
    if device not in {"cuda", "mps", "cpu"}:
        raise ValueError("device must be cuda, mps, or cpu")
    target = Path(output_path).expanduser()
    if not target.is_absolute():
        raise ValueError("output_path must be an absolute local path")
    target = target.resolve()
    if target.suffix.lower() not in {".mp4", ".webm"}:
        raise ValueError("output_path must end in .mp4 or .webm")
    target.parent.mkdir(parents=True, exist_ok=True)

    # Heavy dependencies are imported only after the caller has confirmed loading.
    try:
        import torch
        from diffusers import ModularPipeline
        from diffusers.utils import export_to_video, load_image, load_video
    except ImportError as exc:
        raise RuntimeError(
            "Wan-Animate-2 runtime dependencies are missing; run dependency preflight first"
        ) from exc

    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA was selected but torch reports no available CUDA device")
    dtype = torch.bfloat16 if device == "cuda" and torch.cuda.is_bf16_supported() else torch.float16
    if device == "cpu":
        dtype = torch.float32

    # local_files_only is the hard network/download gate. Do not set trust_remote_code.
    pipeline = ModularPipeline.from_pretrained(
        plan.model_id,
        local_files_only=True,
    )
    pipeline.load_components(dtype=dtype, local_files_only=True)
    pipeline.to(device)

    image = load_image(plan.reference_image)
    driving_video, driving_fps = load_video(plan.driving_video, return_fps=True)
    result: Any = pipeline(
        prompt=plan.prompt,
        image=image,
        driving_video=driving_video,
        driving_video_fps=driving_fps,
        width=plan.width,
        height=plan.height,
        fps=plan.fps,
        segment_frame_length=plan.segment_frame_length,
        num_inference_steps=plan.num_inference_steps,
        output_type="np",
    )
    videos = getattr(result, "videos", None)
    if not videos or videos[0] is None:
        raise RuntimeError("pipeline returned no video frames")
    # Publish only a fully verified artifact. An invalid render must never
    # overwrite an existing good video or leave a misleading target file.
    # Stage in the destination directory so os.replace is same-filesystem.
    with tempfile.NamedTemporaryFile(
        prefix=f".{target.stem}.", suffix=target.suffix,
        dir=target.parent, delete=False,
    ) as staging_file:
        staged = Path(staging_file.name)
    try:
        export_to_video(videos[0], str(staged), fps=plan.fps)
        validate_video_artifact(
            staged, width=plan.width, height=plan.height, fps=plan.fps,
            expected_frames=plan.segment_frame_length,
        )
        # A playable 81-frame file may still be a frozen image.
        inspect_frame_variation(staged, expected_frames=plan.segment_frame_length)
        staged.replace(target)
    finally:
        staged.unlink(missing_ok=True)
    return target
