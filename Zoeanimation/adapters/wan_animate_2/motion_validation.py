"""CPU-only guard against a frozen-frame video masquerading as animation.

Compares checksums of *decoded* frames via FFmpeg's framemd5 muxer. A positive
result establishes only that some pixel content changes, NOT natural movement,
character identity, synchronization, or artistic quality. No AI model is loaded.
"""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess


class FrozenVideoError(RuntimeError):
    """The rendered video has no verifiable frame-to-frame variation."""


def inspect_frame_variation(
    path: Path,
    *,
    expected_frames: int | None = None,
    min_unique_frames: int = 2,
) -> dict[str, int]:
    """Require at least two different decoded video frames, without GPU use."""
    if type(min_unique_frames) is not int or min_unique_frames < 2:
        raise ValueError("min_unique_frames must be an integer >= 2")
    if expected_frames is not None and (
        type(expected_frames) is not int or expected_frames < min_unique_frames
    ):
        raise ValueError("expected_frames must be an integer >= min_unique_frames")
    video = Path(path)
    if not video.is_file() or video.stat().st_size == 0:
        raise FrozenVideoError("video is missing or empty")
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise FrozenVideoError("ffmpeg is required for decoded-frame variation checks")
    try:
        result = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
             "-i", str(video), "-map", "0:v:0", "-an", "-f", "framemd5", "-"],
            capture_output=True, text=True, timeout=120, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise FrozenVideoError("ffmpeg could not check decoded-frame variation") from exc
    if result.returncode != 0:
        raise FrozenVideoError("ffmpeg could not decode video frame checksums")

    hashes = []
    for raw in result.stdout.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = [field.strip() for field in line.split(",", maxsplit=5)]
        if len(fields) != 6 or not fields[5]:
            raise FrozenVideoError("ffmpeg returned malformed frame-checksum data")
        hashes.append(fields[5])
    if not hashes:
        raise FrozenVideoError("video has no decoded video frames")
    if expected_frames is not None and len(hashes) != expected_frames:
        raise FrozenVideoError("decoded frame count does not match requested animation")
    unique = len(set(hashes))
    if unique < min_unique_frames:
        raise FrozenVideoError("decoded video appears frozen: no verified frame variation")
    return {"decoded_frames": len(hashes), "unique_frames": unique}
