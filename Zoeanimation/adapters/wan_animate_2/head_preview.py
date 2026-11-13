"""Isolated 2D head-roll preview using the existing pinned Zoe v5.10 sprites."""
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

from .rig_capture import SOURCE, SOURCE_SHA256
from .artifact_validation import validate_video_artifact
from .motion_validation import inspect_frame_variation

FRAME_COUNT = 81
PIVOT = (350, 218)
HEAD_LAYERS = (0, 1, 15, 16)


def head_roll(frame: int) -> float:
    """One gentle left/right tilt cycle; degrees, not 3D yaw."""
    if type(frame) is not int or not 0 <= frame < FRAME_COUNT:
        raise ValueError("frame must be an integer from 0 to 80")
    return round(4 * math.sin(2 * math.pi * frame / 80), 6)


# Wrap only the sprite transform in the isolated page. All four hair/head
# layers share the same pivot; original image bytes and torso remain untouched.
INSTALL = """() => {
  const original = piece;
  if (layers.length !== 17 || !layers[1].name.startsWith('Head') ||
      ![0,15,16].every(i => layers[i].name.startsWith('Hair')))
    throw Error('unexpected source layer mapping');
  window.__zoeHeadRoll = 0;
  piece = function(idx, x, y, px, py, angle) {
    if (![0,1,15,16].includes(idx)) return original(idx,x,y,px,py,angle);
    ctx.save();
    try {
      ctx.translate(350,218);
      ctx.rotate(window.__zoeHeadRoll * Math.PI / 180);
      ctx.translate(-350,-218);
      return original(idx,x,y,px,py,angle);
    } finally { ctx.restore(); }
  };
}"""

FRAME = """angle => {
  window.__zoeHeadRoll = angle;
  draw();
  const out = document.createElement('canvas');
  out.width=640; out.height=448;
  const g=out.getContext('2d');
  g.fillStyle='#e5e5e5'; g.fillRect(0,0,640,448);
  g.drawImage(document.getElementById('c'),190,0,320,224,0,0,640,448);
  return out.toDataURL('image/png').split(',')[1];
}"""


def capture_head(root: Path, output: Path, *, chromium: str | None = None) -> dict:
    root = Path(root).resolve(strict=True)
    source = (root / SOURCE).resolve(strict=True)
    if not source.is_relative_to(root):
        raise ValueError("rig source must stay inside the repository")
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA256:
        raise ValueError("primary rig source checksum mismatch")
    target = Path(output).absolute()
    if target.suffix.lower() != '.mp4' or target.exists() or target.is_symlink():
        raise ValueError("choose a new MP4 output path")
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        raise RuntimeError('FFmpeg is required')
    from playwright.sync_api import sync_playwright
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.zoe-head-', dir=target.parent) as tmp:
        folder = Path(tmp)
        with sync_playwright() as pw:
            options = {'headless': True, 'args': ['--disable-dev-shm-usage']}
            if chromium:
                options['executable_path'] = chromium
            browser = pw.chromium.launch(**options)
            try:
                page = browser.new_page(viewport={'width':700,'height':1000})
                page.route('**/*', lambda route: route.abort())
                page.set_content(data.decode('utf-8'), wait_until='load', timeout=30000)
                page.wait_for_function("typeof imgs !== 'undefined' && imgs.length === 17 && imgs.every(i => i.complete && i.naturalWidth > 0) && typeof draw === 'function'", timeout=30000)
                page.evaluate(INSTALL)
                for i in range(FRAME_COUNT):
                    encoded = page.evaluate(FRAME, head_roll(i))
                    (folder / f'frame-{i:03}.png').write_bytes(base64.b64decode(encoded, validate=True))
            finally:
                browser.close()
        staged = folder / 'preview.mp4'
        subprocess.run([ffmpeg,'-v','error','-nostdin','-framerate','24','-i',str(folder/'frame-%03d.png'),'-frames:v','81','-c:v','libx264','-pix_fmt','yuv420p','-threads','1',str(staged)],check=True,capture_output=True,timeout=120)
        metadata = validate_video_artifact(staged,width=640,height=448,fps=24,expected_frames=81)
        variation = inspect_frame_variation(staged,expected_frames=81)
        if hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE_SHA256:
            raise RuntimeError('rig source changed during capture')
        os.link(staged,target)
        metadata['path'] = str(target)
    return {'kind':'rig_head_roll_preview','artifact':metadata,'frame_variation':variation,
            'source_sha256':SOURCE_SHA256,'pivot_px':list(PIVOT),'head_roll_degrees':4,
            'gpu_render':False,'yaw_animated':False,'gaze_animated':False,'blink_animated':False,
            'visual_review_required':True,
            'limitations':'Rigid 2D tilt of head and hair sprites; no perspective yaw, eyelid or iris motion, or hair physics.'}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--chromium')
    args=parser.parse_args()
    print(json.dumps(capture_head(args.root,args.output,chromium=args.chromium),indent=2))


if __name__=='__main__':
    main()
