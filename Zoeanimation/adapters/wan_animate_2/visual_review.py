"""Prepare a human-review bundle from an 81-frame smoke clip, without a GPU."""
from __future__ import annotations

import argparse
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from .provenance import fingerprint_file
from .canonical_reference import resolve_canonical_reference

FRAME_INDICES = tuple(range(0, 81, 10))
CHECKS = (
    ("identity", "Face, eye colour, hair and distinctive features match the reference."),
    ("head_turn", "Head rotates naturally without stretching the neck or distorting the face."),
    ("eyes", "Gaze and blinking are coordinated with head movement."),
    ("body", "Body proportions, posture and limb movements remain consistent."),
    ("continuity", "Full playback is smooth, with no jumps, flicker or frozen sections."),
)


def _run(args: list[str]) -> str:
    result = subprocess.run(args, capture_output=True, text=True, timeout=90, check=True)
    return result.stdout


def build_review(reference: Path | None, video: Path, destination: Path, *, canonical_root: Path | None = None) -> Path:
    """Write a new review directory; never overwrite an existing review or source."""
    canonical = None
    if canonical_root is not None:
        if reference is not None:
            raise ValueError("choose a reference or canonical root, not both")
        reference, canonical = resolve_canonical_reference(canonical_root)
    if reference is None:
        raise ValueError("reference artwork is required")
    reference, video = Path(reference).resolve(strict=True), Path(video).resolve(strict=True)
    destination = Path(destination).absolute()
    if destination.exists() or destination.is_symlink():
        raise ValueError("review destination already exists")
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("FFmpeg and ffprobe are required")
    sources = {"reference": fingerprint_file(reference), "video": fingerprint_file(video)}
    if canonical is not None and sources["reference"] != canonical["reference_fingerprint"]:
        raise ValueError("canonical artwork changed before review")
    metadata = json.loads(_run([
        ffprobe, "-v", "error", "-count_frames", "-select_streams", "v",
        "-show_entries", "stream=nb_read_frames,avg_frame_rate", "-of", "json", str(video),
    ]))
    streams = metadata.get("streams", [])
    if len(streams) != 1 or streams[0].get("nb_read_frames") != "81":
        raise ValueError("review requires exactly one video stream with 81 decoded frames")
    if Fraction(streams[0].get("avg_frame_rate", "0")) != 24:
        raise ValueError("review requires 24 FPS")

    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".zoe-review-", dir=destination.parent) as temp:
        bundle = Path(temp) / "bundle"
        bundle.mkdir()
        common = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-filter_threads", "1"]
        fit = "scale=160:200:force_original_aspect_ratio=decrease,pad=160:200:(ow-iw)/2:(oh-ih)/2,setsar=1"
        select = "+".join(f"eq(n\\,{n})" for n in FRAME_INDICES)
        _run(common + ["-i", str(reference), "-map", "0:v:0", "-vf", fit,
                       "-frames:v", "1", "-threads", "1", str(bundle / "reference.png")])
        _run(common + ["-i", str(video), "-map", "0:v:0",
                       "-vf", f"select={select},{fit},tile=3x3",
                       "-frames:v", "1", "-threads", "1", str(bundle / "contact_sheet.png")])
        for name in ("reference.png", "contact_sheet.png"):
            if not (bundle / name).is_file() or not (bundle / name).stat().st_size:
                raise RuntimeError(f"review image missing: {name}")
        if sources != {"reference": fingerprint_file(reference), "video": fingerprint_file(video)}:
            raise RuntimeError("source changed during review extraction")
        manifest = {
            "schema_version": 1,
            "status": "pending_human_review",
            "source_fingerprints": sources,
            "canonical_reference": canonical,
            "frame_order": "row-major, left to right, top to bottom",
            "samples": [{"frame_index": n, "nominal_seconds": n / 24} for n in FRAME_INDICES],
            "checks": [{"id": key, "criterion": value, "status": "not_reviewed"} for key, value in CHECKS],
            "limitations": "Samples are not a motion or identity verdict. Watch full playback to judge continuity and blinking.",
        }
        (bundle / "review.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        if destination.exists() or destination.is_symlink():
            raise ValueError("review destination already exists")
        bundle.rename(destination)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    reference_group = parser.add_mutually_exclusive_group(required=True)
    reference_group.add_argument("--reference", type=Path)
    reference_group.add_argument("--canonical-root", type=Path, help="ZoeOS checkout containing pinned v5.10 artwork")
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--destination", required=True, type=Path)
    args = parser.parse_args()
    print(build_review(args.reference, args.video, args.destination, canonical_root=args.canonical_root))


if __name__ == "__main__":
    main()
