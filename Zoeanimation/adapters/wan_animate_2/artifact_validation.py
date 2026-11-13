"""Fail-closed validation of a real, decodable Wan-Animate-2 video artifact.

This uses ffprobe on the rendered file; file extension and nonzero byte size
are not evidence of a playable video. No model weights or network are used.
"""
from __future__ import annotations

from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any


class VideoArtifactError(RuntimeError):
    """A video artifact could not be independently verified."""


def _positive_float(value: Any, field: str) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise VideoArtifactError(f"ffprobe did not report a valid {field}") from exc
    if not 0 < parsed < float("inf"):
        raise VideoArtifactError(f"ffprobe did not report a positive {field}")
    return parsed


def validate_video_artifact(
    path: Path,
    *,
    width: int,
    height: int,
    fps: int,
    min_frames: int = 2,
    expected_frames: int | None = None,
    reference_size: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """Decode-probe video, matching FPS/frames and reference-image geometry.

    width/height specify the *target area* for Wan-Animate-2 rather than
    mandatory final dimensions. When reference_size=(width,height) is given,
    accept the reference aspect ratio within rounding tolerance and a bounded
    area; otherwise retain strict dimensions for callers without a reference.
    ffprobe -count_frames counts decoded frames rather than nb_frames metadata.
    """
    target = Path(path)
    if not target.is_file() or target.stat().st_size <= 0:
        raise VideoArtifactError("video artifact is missing or empty")
    if target.suffix.lower() not in {".mp4", ".webm"}:
        raise VideoArtifactError("video artifact must be MP4 or WebM")
    executable = shutil.which("ffprobe")
    if not executable:
        raise VideoArtifactError("ffprobe is required to validate generated video")

    try:
        probe = subprocess.run(
            [
                executable, "-v", "error", "-count_frames",
                "-show_entries",
                "stream=codec_type,codec_name,width,height,avg_frame_rate,nb_read_frames:"
                "format=duration,format_name",
                "-of", "json", str(target),
            ],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VideoArtifactError("ffprobe could not inspect the video artifact") from exc
    if probe.returncode != 0:
        raise VideoArtifactError("ffprobe could not decode the video artifact")
    try:
        data = json.loads(probe.stdout)
    except (ValueError, TypeError) as exc:
        raise VideoArtifactError("ffprobe returned invalid JSON") from exc
    if not isinstance(data, dict):
        raise VideoArtifactError("ffprobe returned invalid video metadata")

    streams = data.get("streams")
    if not isinstance(streams, list):
        raise VideoArtifactError("ffprobe found no video streams")
    video_streams = [
        stream for stream in streams
        if isinstance(stream, dict) and stream.get("codec_type") == "video"
    ]
    if len(video_streams) != 1:
        raise VideoArtifactError("artifact must contain exactly one video stream")
    stream = video_streams[0]
    actual_width, actual_height = stream.get("width"), stream.get("height")
    if any(type(value) is not int or value <= 0 for value in (actual_width, actual_height)):
        raise VideoArtifactError("rendered video dimensions are invalid")
    if reference_size is None:
        if actual_width != width or actual_height != height:
            raise VideoArtifactError("rendered video dimensions do not match the plan")
    else:
        if (
            not isinstance(reference_size, tuple)
            or len(reference_size) != 2
            or any(type(value) is not int or value <= 0 for value in reference_size)
        ):
            raise ValueError("reference_size must be a (positive width, positive height) tuple")
        if any(type(value) is not int or value <= 0 for value in (width, height)):
            raise ValueError("target width and height must be positive integers")
        reference_width, reference_height = reference_size
        source_ratio = reference_width / reference_height
        output_ratio = actual_width / actual_height
        if abs(output_ratio / source_ratio - 1.0) > 0.08:
            raise VideoArtifactError("rendered video aspect ratio does not match reference image")
        # Wan-Animate-2 uses width*height as a *target area* and rounds down
        # to spatial VAE/transformer patch multiples. It can thus render a
        # different W/H from the plan while retaining the source's aspect.
        output_area = actual_width * actual_height
        target_area = width * height
        if not (target_area * 0.65 <= output_area <= target_area * 1.02):
            raise VideoArtifactError("rendered video area is inconsistent with target area")

    codec = stream.get("codec_name")
    codecs = {".mp4": {"h264", "hevc", "av1"}, ".webm": {"vp8", "vp9", "av1"}}
    if codec not in codecs[target.suffix.lower()]:
        raise VideoArtifactError("rendered video has an unexpected container/codec pairing")

    try:
        actual_fps = float(Fraction(str(stream.get("avg_frame_rate", "0"))))
    except (ValueError, ZeroDivisionError, TypeError) as exc:
        raise VideoArtifactError("ffprobe returned an invalid frame rate") from exc
    if not 0 < actual_fps < float("inf") or abs(actual_fps - fps) > 0.5:
        raise VideoArtifactError("rendered video frame rate does not match the plan")
    try:
        frames = int(stream.get("nb_read_frames", "0"))
    except (ValueError, TypeError, OverflowError) as exc:
        raise VideoArtifactError("ffprobe returned an invalid decoded frame count") from exc
    if frames < min_frames:
        raise VideoArtifactError("rendered video contains too few decoded frames")
    if expected_frames is not None:
        if type(expected_frames) is not int or expected_frames < min_frames:
            raise ValueError("expected_frames must be an integer >= min_frames")
        if frames != expected_frames:
            raise VideoArtifactError("rendered video decoded frame count does not match the plan")

    container = data.get("format")
    if not isinstance(container, dict):
        raise VideoArtifactError("ffprobe did not report a video container")
    duration = _positive_float(container.get("duration"), "duration")
    if duration + (1 / fps) < frames / actual_fps:
        raise VideoArtifactError("rendered video duration is inconsistent with decoded frames")
    return {
        "path": str(target.resolve()),
        "codec": codec,
        "width": actual_width,
        "height": actual_height,
        "fps": actual_fps,
        "decoded_frames": frames,
        "duration_seconds": duration,
        "size_bytes": target.stat().st_size,
    }
