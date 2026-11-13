"""Explicit, opt-in 81-frame Wan-Animate-2 GPU smoke test.

Dry-run by default. Does not download checkpoints or install dependencies.
Run from the repository root with a local reference image and driving video.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from Zoeanimation.adapters.wan_animate_2.provenance import capture_sources, fingerprint_file
from Zoeanimation.adapters.wan_animate_2.request import (
    WanAnimate2Request, prepare_request,
)


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    reference_group = parser.add_mutually_exclusive_group(required=True)
    reference_group.add_argument("--reference-image", type=Path)
    reference_group.add_argument("--canonical-root", type=Path, help="ZoeOS checkout containing pinned v5.10 artwork")
    parser.add_argument("--driving-video", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--prompt", default="Zoe turns her head naturally and looks toward camera.")
    parser.add_argument("--preset", choices=("base", "distilled"), default="distilled")
    parser.add_argument("--host-report", action="store_true", help="Include read-only GPU and model-cache diagnostics")
    parser.add_argument("--cache-root", type=Path, help="Optional Hugging Face hub cache directory")
    parser.add_argument("--execute", action="store_true", help="Actually load locally cached model and render")
    parser.add_argument("--confirm-model-load", action="store_true", help="Explicitly permit expensive model loading")
    return parser


def run(argv: list[str] | None = None) -> dict[str, object]:
    args = make_parser().parse_args(argv)
    if args.execute and not args.confirm_model_load:
        raise ValueError("--execute requires --confirm-model-load")
    if not args.output.is_absolute() or args.output.suffix.lower() != ".mp4":
        raise ValueError("--output must be an absolute .mp4 path")
    canonical = None
    reference_image = args.reference_image
    if args.canonical_root is not None:
        from Zoeanimation.adapters.wan_animate_2.canonical_reference import resolve_canonical_reference
        reference_image, canonical = resolve_canonical_reference(args.canonical_root)
    plan = prepare_request(WanAnimate2Request(
        reference_image=reference_image,
        driving_video=args.driving_video,
        prompt=args.prompt,
        preset=args.preset,
        width=640,
        height=800,
        fps=24,
        segment_frame_length=81,
    ))
    reference = Path(plan.reference_image)
    driving = Path(plan.driving_video)
    sources = capture_sources(reference, driving)
    if canonical is not None and sources["reference_image"] != canonical["reference_fingerprint"]:
        raise ValueError("canonical artwork changed before render")
    report: dict[str, object] = {
        "mode": "dry_run",
        "model_id": plan.model_id,
        "width": plan.width,
        "height": plan.height,
        "fps": plan.fps,
        "expected_frames": plan.segment_frame_length,
        "output": str(args.output),
        "generation_verified": False,
        "source_fingerprints": sources,
        "canonical_reference": canonical,
        "preset": plan.preset,
        "prompt": plan.prompt,
        "num_inference_steps": plan.num_inference_steps,
        "visual_review_required": True,
    }
    cache_root = args.cache_root.expanduser().resolve() if args.cache_root is not None else None
    if args.host_report or args.execute:
        from Zoeanimation.adapters.wan_animate_2.hardware_preflight import inspect_host
        host = inspect_host(preset=args.preset, cache_root=cache_root)
        report["host_preflight"] = host
        if args.execute and host["blockers"]:
            raise RuntimeError(
                "Host preflight blocked render: " + ", ".join(host["blockers"])
            )
    if args.execute:
        # Heavy runtime imports follow the explicit host preflight/consent gates.
        from Zoeanimation.adapters.wan_animate_2.executor import execute_plan
        from Zoeanimation.adapters.wan_animate_2.artifact_validation import validate_video_artifact
        from Zoeanimation.adapters.wan_animate_2.input_validation import validate_inputs
        # Explicit --cache-root must select the same cache at load time.
        load_options = {"cache_root": cache_root} if cache_root is not None else {}
        artifact = execute_plan(
            plan, args.output, device="cuda", confirm_model_load=True,
            **load_options,
        )
        # The actual output W/H follows the reference-image aspect ratio.
        # Probe real dimensions rather than rejecting legitimate portrait clips.
        source = validate_inputs(
            Path(plan.reference_image), Path(plan.driving_video),
            required_frames=plan.segment_frame_length,
            output_fps=plan.fps,
        )
        report["artifact"] = validate_video_artifact(
            artifact, width=plan.width, height=plan.height, fps=plan.fps,
            expected_frames=plan.segment_frame_length,
            reference_size=tuple(source["image_dimensions"]),
        )
        report["mode"] = "gpu_render"
        report["output_fingerprint"] = fingerprint_file(artifact)
        report["sources_unchanged"] = capture_sources(reference, driving) == sources
        report["generation_verified"] = report["sources_unchanged"]
        if not report["sources_unchanged"]:
            report["review_warning"] = "Source files changed during the render; provenance is inconclusive."
    return report


def main() -> None:
    try:
        print(json.dumps(run(), indent=2, sort_keys=True))
    except (ValueError, RuntimeError) as exc:
        raise SystemExit(f"Smoke test blocked: {exc}") from exc


if __name__ == "__main__":
    main()
