"""Trim and resample a local driving video to the 81-frame smoke contract."""
from __future__ import annotations

import argparse
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from .motion_validation import inspect_frame_variation
from .provenance import fingerprint_file


class MotionPreparationError(RuntimeError):
    """The driving clip could not be prepared safely."""


def _run(command: list[str]) -> str:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MotionPreparationError("media preparation could not complete") from exc
    if result.returncode:
        raise MotionPreparationError("media preparation failed: " + result.stderr[-500:])
    return result.stdout


def prepare_motion(source: Path, output: Path, *, start_seconds: float = 0.0) -> dict:
    """Create a new 81-frame/24 FPS MP4 without stretching or looping the source.

    Pixel variation is not evidence that a person is visible or that motion is natural.
    """
    source = Path(source).resolve(strict=True)
    output = Path(output).absolute()
    if not source.is_file() or not source.stat().st_size:
        raise ValueError("source must be a nonempty local file")
    if output.suffix.lower() != ".mp4":
        raise ValueError("output must be an MP4")
    if output.exists() or output.is_symlink():
        raise ValueError("output already exists; choose a new path")
    if not isinstance(start_seconds, (int, float)) or isinstance(start_seconds, bool) or not math.isfinite(start_seconds) or start_seconds < 0:
        raise ValueError("start_seconds must be finite and nonnegative")
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise MotionPreparationError("FFmpeg and ffprobe are required")
    original = fingerprint_file(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".zoe-motion-", dir=output.parent) as tmp:
        staged = Path(tmp) / "motion.mp4"
        _run([ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-xerror",
              "-ss", str(start_seconds), "-i", str(source), "-map", "0:v:0",
              "-an", "-sn", "-dn", "-vf", "fps=24,pad=ceil(iw/2)*2:ceil(ih/2)*2",
              "-frames:v", "81", "-c:v", "libx264", "-pix_fmt", "yuv420p",
              "-threads", "1", "-movflags", "+faststart", str(staged)])
        metadata = json.loads(_run([ffprobe, "-v", "error", "-count_frames", "-show_entries",
                                   "stream=codec_type,nb_read_frames,avg_frame_rate,width,height",
                                   "-of", "json", str(staged)]))
        streams = metadata.get("streams", [])
        if len(streams) != 1 or streams[0].get("codec_type") != "video":
            raise MotionPreparationError("prepared clip must contain exactly one video stream")
        stream = streams[0]
        if stream.get("nb_read_frames") != "81" or Fraction(stream.get("avg_frame_rate", "0")) != 24:
            raise MotionPreparationError("source segment must yield 81 decoded frames at 24 FPS; no looping or padding")
        variation = inspect_frame_variation(staged, expected_frames=81)
        if fingerprint_file(source) != original:
            raise MotionPreparationError("source changed during preparation")
        prepared = fingerprint_file(staged)
        # A same-filesystem hard link publishes a new file atomically and fails
        # if another process has already created the destination.
        os.link(staged, output)
    return {
        "output": str(output), "source_fingerprint": original,
        "output_fingerprint": prepared, "start_seconds": start_seconds,
        "decoded_frames": 81, "fps": 24, "duration_seconds": 81 / 24,
        "dimensions": [stream["width"], stream["height"]],
        "frame_variation": variation, "motion_reference_reviewed": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--start-seconds", type=float, default=0.0)
    args = parser.parse_args()
    print(json.dumps(prepare_motion(args.source, args.output, start_seconds=args.start_seconds), indent=2))


if __name__ == "__main__":
    main()
