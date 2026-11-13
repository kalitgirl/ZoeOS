"""Capture a deterministic limb-motion preview from pinned Zoe v5.10 artwork."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

SOURCE = Path("zoeos_ui/assets/zoe-v510-primary.html")
SOURCE_SHA256 = "8366a42bc6612f4469f27d67700b22c9cd434457ef90a5fdec0d076da2726f86"
KEYS = ("sl", "el", "sr", "er", "hl", "kl", "hr", "kr")


def pose_at(frame: int) -> dict[str, float]:
    """Neutral -> gentle asymmetric limb gesture -> neutral, at fixed frame times."""
    if type(frame) is not int or not 0 <= frame <= 80:
        raise ValueError("frame must be an integer from 0 to 80")
    amount = math.sin(math.pi * frame / 80) ** 2 if 0 < frame < 80 else 0.0
    angles = (8, 14, -4, -6, 2, 3, -2, -3)
    return {key: round(angle * amount, 6) for key, angle in zip(KEYS, angles)}


def capture(root: Path, output: Path, *, chromium: str | None = None) -> dict:
    """Use the checked-in source rig, never an AI model or a substitute sprite."""
    root = Path(root).resolve(strict=True)
    source = (root / SOURCE).resolve(strict=True)
    if not source.is_relative_to(root):
        raise ValueError("rig source must stay inside the repository")
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA256:
        raise ValueError("primary rig source checksum mismatch")
    target = Path(output).absolute()
    if target.suffix.lower() != ".mp4" or target.exists() or target.is_symlink():
        raise ValueError("choose a new MP4 output path")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required")
    from playwright.sync_api import sync_playwright
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".zoe-rig-", dir=target.parent) as temp:
        directory = Path(temp)
        with sync_playwright() as pw:
            options = {"headless": True, "args": ["--disable-dev-shm-usage"]}
            if chromium:
                options["executable_path"] = chromium
            browser = pw.chromium.launch(**options)
            try:
                page = browser.new_page(viewport={"width": 700, "height": 1000})
                page.route("**/*", lambda route: route.abort())
                page.set_content(data.decode("utf-8"), wait_until="load", timeout=30000)
                page.wait_for_function("typeof imgs !== 'undefined' && imgs.length === 17 && imgs.every(i => i.complete && i.naturalWidth > 0) && typeof draw === 'function'", timeout=30000)
                for index in range(81):
                    encoded = page.evaluate("""pose => {
                        Object.assign(vals, pose); draw();
                        const source = document.getElementById('c');
                        if (source.width !== 700 || source.height !== 1000) throw Error('wrong rig canvas');
                        const out = document.createElement('canvas');
                        out.width = 700; out.height = 1000;
                        const context = out.getContext('2d');
                        context.fillStyle = '#e5e5e5'; context.fillRect(0,0,700,1000);
                        context.drawImage(source,0,0);
                        return out.toDataURL('image/png').split(',')[1];
                    }""", pose_at(index))
                    (directory / f"frame-{index:03}.png").write_bytes(base64.b64decode(encoded, validate=True))
            finally:
                browser.close()
        staged = directory / "preview.mp4"
        subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-framerate", "24",
                        "-i", str(directory / "frame-%03d.png"), "-frames:v", "81",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-threads", "1",
                        str(staged)], check=True, capture_output=True, timeout=120)
        from .artifact_validation import validate_video_artifact
        from .motion_validation import inspect_frame_variation
        metadata = validate_video_artifact(staged, width=700, height=1000, fps=24, expected_frames=81)
        variation = inspect_frame_variation(staged, expected_frames=81)
        if hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE_SHA256:
            raise RuntimeError("rig source changed during capture")
        os.link(staged, target)
        metadata["path"] = str(target)
    return {"kind": "rig_preview", "artifact": metadata, "frame_variation": variation,
            "source_sha256": SOURCE_SHA256, "gpu_render": False,
            "visual_review_required": True, "head_and_gaze_animated": False,
            "limitations": "Limb-angle preview only; no physical balance or foot-lock guarantee."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--chromium", help="Optional installed Chromium executable")
    args = parser.parse_args()
    print(json.dumps(capture(args.root, args.output, chromium=args.chromium), indent=2))


if __name__ == "__main__":
    main()
