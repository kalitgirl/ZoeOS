"""Decode-check Wan-Animate-2 reference and driving inputs before model loading.

Uses FFprobe and FFmpeg only; never modifies assets, runs a model, or downloads
anything. The frame length requirement covers a full requested motion segment.
"""
from __future__ import annotations

from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any


class AnimationInputError(RuntimeError):
    """An input does not contain the decodable media required for a render."""


def _run(command: list[str], *, timeout: int = 90) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AnimationInputError("media inspection could not complete") from exc
    if result.returncode:
        raise AnimationInputError("media input could not be decoded")
    return result


def _probe(path: Path, executable: str) -> dict[str, Any]:
    result = _run([
        executable, "-v", "error", "-count_frames", "-show_entries",
        "stream=codec_type,width,height,avg_frame_rate,nb_read_frames:format=duration",
        "-of", "json", str(path),
    ])
    try:
        data = json.loads(result.stdout)
    except (ValueError, TypeError) as exc:
        raise AnimationInputError("media probe returned invalid JSON") from exc
    if not isinstance(data, dict):
        raise AnimationInputError("media probe returned invalid metadata")
    return data


def _video_stream(data: dict[str, Any]) -> dict[str, Any]:
    streams = data.get("streams")
    if not isinstance(streams, list):
        raise AnimationInputError("media has no video stream")
    found = [s for s in streams if isinstance(s, dict) and s.get("codec_type") == "video"]
    if len(found) != 1:
        raise AnimationInputError("expected exactly one video stream")
    stream = found[0]
    if not all(type(stream.get(key)) is int and stream[key] > 0 for key in ("width", "height")):
        raise AnimationInputError("video stream dimensions are invalid")
    return stream


def validate_inputs(
    reference_image: Path,
    driving_video: Path,
    *,
    required_frames: int = 81,
) -> dict[str, Any]:
    """Verify one decoded image and enough frames of actual driving footage."""
    if type(required_frames) is not int or required_frames < 2:
        raise ValueError("required_frames must be an integer >= 2")
    image, video = Path(reference_image), Path(driving_video)
    for field, path in (("reference_image", image), ("driving_video", video)):
        if not path.is_file() or path.stat().st_size == 0:
            raise AnimationInputError(f"{field} is missing or empty")
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise AnimationInputError("ffmpeg and ffprobe are required to verify inputs")

    image_stream = _video_stream(_probe(image, ffprobe))
    _run([ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
          "-i", str(image), "-map", "0:v:0", "-frames:v", "1", "-f", "null", "-"], timeout=45)

    video_stream = _video_stream(_probe(video, ffprobe))
    try:
        frames = int(video_stream.get("nb_read_frames", "0"))
    except (TypeError, ValueError, OverflowError) as exc:
        raise AnimationInputError("driving video has no valid decoded frame count") from exc
    if frames < required_frames:
        raise AnimationInputError("driving video is too short for the requested frame segment")
    try:
        fps = float(Fraction(str(video_stream.get("avg_frame_rate", "0"))))
    except (ValueError, ZeroDivisionError, TypeError) as exc:
        raise AnimationInputError("driving video has an invalid frame rate") from exc
    if not 0 < fps < float("inf"):
        raise AnimationInputError("driving video frame rate must be positive")
    return {
        "image_dimensions": [image_stream["width"], image_stream["height"]],
        "driving_dimensions": [video_stream["width"], video_stream["height"]],
        "driving_decoded_frames": frames,
        "driving_fps": fps,
        "required_frames": required_frames,
    }
