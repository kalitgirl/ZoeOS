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
from .input_validation import validate_inputs


def execute_plan(
    plan: WanAnimate2Plan,
    output_path: Path,
    *,
    device: str = "cuda",
    confirm_model_load: bool = False,
    cache_root: Path | None = None,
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
    # Never replace the user's reference artwork or driving motion file.
    for source in (Path(plan.reference_image), Path(plan.driving_video)):
        if target == source.resolve() or (target.exists() and source.exists() and target.samefile(source)):
            raise ValueError("output_path must not replace a source input")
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
    if device == "cuda" and not torch.cuda.is_bf16_supported():
        raise RuntimeError(
            "Wan-Animate-2 CUDA smoke render requires verified bf16 support; "
            "fp16 fallback has not been validated"
        )
    dtype = torch.bfloat16 if device == "cuda" else (
        torch.float32 if device == "cpu" else torch.float16
    )

    # Fail before the expensive CUDA model load when source artwork/video is
    # corrupt, unsupported or shorter than the requested 81-frame segment.
    source_report = None
    if device == "cuda":
        source_report = validate_inputs(
            Path(plan.reference_image), Path(plan.driving_video),
            required_frames=plan.segment_frame_length,
            output_fps=plan.fps,
        )

    # local_files_only is the hard network/download gate. Do not set trust_remote_code.
    # Use the same explicit hub cache for both configuration and component
    # loading; the smoke command must not validate one cache and load another.
    load_kwargs: dict[str, Any] = {"local_files_only": True}
    if cache_root is not None:
        load_kwargs["cache_dir"] = str(Path(cache_root).expanduser().resolve())
    pipeline = ModularPipeline.from_pretrained(plan.model_id, **load_kwargs)
    pipeline.load_components(dtype=dtype, **load_kwargs)
    if device == "cuda":
        # Official Wan-Animate-2 example: the transformer and per-segment
        # conditioning K/V cache do not fit together on an 80 GB card at
        # default size. Never put the whole pipeline on CUDA at once.
        try:
            transformer = pipeline.transformer
            transformer.enable_group_offload(
                onload_device=torch.device("cuda"),
                offload_device=torch.device("cpu"),
                offload_type="block_level",
                use_stream=True,
            )
            pipeline.text_encoder.to("cuda")
            pipeline.image_encoder.to("cuda")
            pipeline.vae.to("cuda")
            transformer.compile_repeated_blocks(fullgraph=False)
        except AttributeError as exc:
            raise RuntimeError(
                "Wan-Animate-2 CUDA components lack the required streaming "
                "offload/compilation API; verify pinned Diffusers and Torch"
            ) from exc
    else:
        # Non-CUDA paths remain offline contract tests, not GPU-ready claims.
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
        output="videos",
    )
    # The official ModularPipeline example returns the requested "videos"
    # output directly; retain compatibility with structured mock/results.
    if isinstance(result, (list, tuple)):
        videos = result
    elif isinstance(result, dict):
        videos = result.get("videos")
    else:
        videos = getattr(result, "videos", None)
    if videos is None or len(videos) == 0 or videos[0] is None:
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
        validation_args = {
            "width": plan.width,
            "height": plan.height,
            "fps": plan.fps,
            "expected_frames": plan.segment_frame_length,
        }
        if source_report is not None:
            validation_args["reference_size"] = tuple(
                source_report["image_dimensions"]
            )
        validate_video_artifact(staged, **validation_args)
        # A playable 81-frame file may still be a frozen image.
        inspect_frame_variation(staged, expected_frames=plan.segment_frame_length)
        staged.replace(target)
    finally:
        staged.unlink(missing_ok=True)
    return target
