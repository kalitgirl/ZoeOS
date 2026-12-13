"""Explicit, local-cache-only Wan-Animate-2 execution boundary.

This module is deliberately not wired into ZoeOS routing. A host integration must
call execute_plan() with confirm_model_load=True after its own preflight/consent.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable
from time import perf_counter_ns

from ...execution_telemetry import completed_artifact_telemetry, StageTelemetry
from ...worker_evidence import execution_identity
from ...checkpoint_selection import CheckpointSelection, resolve_checkpoint
from ...reviewed_component_loader import ComponentReview, load_reviewed_components
from ...reviewed_job import encode_reviewed_job
from ...runtime_selection import RuntimeSelection, select_runtime

from .request import MODEL_IDS, WanAnimate2Plan
from .artifact_validation import validate_video_artifact


def execute_plan(
    plan: WanAnimate2Plan,
    output_path: Path,
    *,
    device: str = "cuda",
    confirm_model_load: bool = False,
    telemetry_sink: Callable[[dict], None] | None = None,
    synchronize_accelerator: bool = False,
    checkpoint: CheckpointSelection | None = None,
    external_components: dict[str, CheckpointSelection] | None = None,
    component_review: ComponentReview | None = None,
    runtime_selection: RuntimeSelection | None = None,
    progress_sink: Callable[[str], None] | None = None,
) -> Path:
    """Run a planned generation using only model files already present locally.

    No automatic download is allowed. Heavy model loading requires explicit
    confirmation. A hardware-specific smoke render remains a required validation.
    Optional telemetry is delivered only after artifact validation succeeds;
    a telemetry error can propagate after the output file has been written.
    """
    if confirm_model_load is not True:
        raise RuntimeError("model loading requires explicit confirm_model_load=True")
    if plan.generation_ready or plan.state_modified:
        raise ValueError("plan must be a review-only plan, not a promoted/modified state")
    if plan.adapter_id != "wan_animate_2" or plan.preset not in MODEL_IDS:
        raise ValueError("unrecognized Wan-Animate-2 plan")
    if plan.model_id != MODEL_IDS[plan.preset]:
        raise ValueError("model ID does not match the selected preset")
    if device not in {"cuda", "mps", "cpu"}:
        raise ValueError("device must be cuda, mps, or cpu")
    if runtime_selection is not None and (not isinstance(runtime_selection, RuntimeSelection)
            or runtime_selection.torch_device != device):
        raise ValueError("Runtime selection does not match device")
    target = Path(output_path).expanduser()
    if not target.is_absolute():
        raise ValueError("output_path must be an absolute local path")
    target = target.resolve()
    if target.suffix.lower() not in {".mp4", ".webm"}:
        raise ValueError("output_path must end in .mp4 or .webm")
    if telemetry_sink is not None and not callable(telemetry_sink):
        raise ValueError("telemetry_sink must be callable")
    if type(synchronize_accelerator) is not bool or (synchronize_accelerator and telemetry_sink is None):
        raise ValueError("Synchronization requires an explicit boolean and telemetry sink")
    if progress_sink is not None and not callable(progress_sink):
        raise ValueError("Invalid progress sink")
    def progress(stage):
        if progress_sink is not None:
            progress_sink(stage)
    progress("model_loading")
    started_ns = perf_counter_ns() if telemetry_sink is not None else None
    reviewed = encode_reviewed_job(checkpoint, external_components, component_review)
    source = plan.model_id
    reviewed_report = None
    integrity = None
    if checkpoint is not None:
        snapshot, integrity = resolve_checkpoint(checkpoint, plan.model_id)
        if reviewed is None and integrity["component_lock"]["status"] != "declared_references_locked":
            raise ValueError("Pinned execution requires resolved component references")
        source = str(snapshot)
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

    if runtime_selection is not None:
        dtype = select_runtime(torch, runtime_selection)
    else:
        if device == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("CUDA was selected but torch reports no available CUDA device")
        dtype = torch.bfloat16 if device == "cuda" and torch.cuda.is_bf16_supported() else torch.float16
        if device == "cpu":
            dtype = torch.float32

    stages = (StageTelemetry(torch, device, synchronize_accelerator=synchronize_accelerator)
              if telemetry_sink is not None else None)

    # local_files_only is the hard network/download gate. Do not set trust_remote_code.
    pipeline = ModularPipeline.from_pretrained(
        source,
        local_files_only=True,
    )
    if reviewed is not None:
        reviewed_report = load_reviewed_components(
            pipeline, checkpoint, external_components, review=component_review, dtype=dtype,
            confirm_model_load=True,
        )
    elif checkpoint is None:
        pipeline.load_components(dtype=dtype, local_files_only=True)
    else:
        pipeline.load_components(dtype=dtype, local_files_only=True,
                                 pretrained_model_name_or_path=source)
        # Recheck the local bytes after loading; this is not a file-open trace.
        _, rechecked = resolve_checkpoint(checkpoint, plan.model_id)
        if (rechecked["component_lock"]["status"] != "declared_references_locked"
                or rechecked["component_lock"]["lock_sha256"] != integrity["component_lock"]["lock_sha256"]):
            raise RuntimeError("Component lock changed during loading")
        integrity = rechecked
    pipeline.to(device)
    if stages is not None:
        stages.mark("model_loading")

    progress("input_preparation")
    image = load_image(plan.reference_image)
    driving_video, driving_fps = load_video(plan.driving_video, return_fps=True)
    if stages is not None:
        stages.mark("input_preparation")
    progress("inference")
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
    if stages is not None:
        stages.mark("inference")
    videos = getattr(result, "videos", None)
    if not videos or videos[0] is None:
        raise RuntimeError("pipeline returned no video frames")
    progress("video_encoding")
    export_to_video(videos[0], str(target), fps=plan.fps)
    if stages is not None:
        stages.mark("video_encoding")
    progress("video_validation")
    validation = validate_video_artifact(
        target, width=plan.width, height=plan.height, fps=plan.fps,
    )
    if telemetry_sink is not None:
        stages.mark("video_validation")
        report = completed_artifact_telemetry(target, started_ns, backend=device)
        report.update(stages.report())
        report["execution_identity"] = execution_identity(plan, torch, device, dtype, validation)
        if runtime_selection is not None:
            from dataclasses import asdict
            report["explicit_runtime_selection"] = asdict(runtime_selection)
        if integrity is not None:
            report["checkpoint_selection"] = integrity
        if reviewed_report is not None:
            report["reviewed_component_loading"] = reviewed_report
        telemetry_sink(report)
    return target
