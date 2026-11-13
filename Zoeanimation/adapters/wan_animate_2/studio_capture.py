"""Export approved Zoe Rig Studio actor frames, separately from the live v5.10 rig."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from .artifact_validation import validate_video_artifact
from .motion_validation import inspect_frame_variation

STUDIO_SHA256 = '143859406538eb391a2a3796ddc5dfb287bd167f141c6d9ca2cf3f7697e7995e'
IDENTITY = {'id':'char_6f8f48ce6e9c70f22207bcf0765802d506989d3adf24c723ddcc9eb606e4284a', 'core_id':'core_ed9496ce108d08094ac3b355b8888e83804c716f67950c1fece60a19a856d056', 'rig_sha256':'fc7f7770a7b65dfcecb8c0ba5b13603ba973f4808ef2e79dfb25c625e46fc99a'}
FRAME = '''index => {
  const studio=window.ZOE_STUDIO, actor=window.zoeStageActor;
  const result=actor.render(studio.character.dna,index,24,'wave','covered',{
    strength:.65,facialExpression:'neutral',eyePose:'auto',blink:true,blinkHoldMs:150});
  if(JSON.stringify(result.core)!==JSON.stringify(studio.character.dna.core)) throw Error('actor core mismatch');
  const source=actor.frameCanvas();
  if(source.width!==700||source.height!==1000)throw Error('unexpected actor canvas');
  const out=document.createElement('canvas');out.width=700;out.height=1000;
  const g=out.getContext('2d');g.fillStyle='#e5e5e5';g.fillRect(0,0,700,1000);g.drawImage(source,0,0);
  return out.toDataURL('image/png').split(',')[1];
}'''


def capture_studio(source: Path, output: Path, *, chromium: str | None = None) -> dict:
    """Capture 81 exact actor frames; no production avatar changes or GPU model."""
    source=Path(source).resolve(strict=True)
    data=source.read_bytes()
    if hashlib.sha256(data).hexdigest()!=STUDIO_SHA256:
        raise ValueError('studio source checksum mismatch')
    target=Path(output).absolute()
    if target.suffix.lower()!='.mp4' or target.exists() or target.is_symlink():
        raise ValueError('choose a new MP4 output path')
    ffmpeg=shutil.which('ffmpeg')
    if not ffmpeg: raise RuntimeError('FFmpeg is required')
    from playwright.sync_api import sync_playwright
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.zoe-studio-',dir=target.parent) as tmp:
        folder=Path(tmp)
        with sync_playwright() as pw:
            opts={'headless':True,'args':['--disable-dev-shm-usage']}
            if chromium: opts['executable_path']=chromium
            browser=pw.chromium.launch(**opts)
            try:
                page=browser.new_page(viewport={'width':700,'height':1000})
                page.route('**/*',lambda route:route.abort())
                page.set_content(data.decode('utf-8'),wait_until='load',timeout=30000)
                page.wait_for_function("window.zoeStageActor?.contract === 'zoe-rig-actor-v2' && window.zoeStudio?.contract === 'zoe-rig-studio-v1' && document.getElementById('status')?.textContent.includes('Body layer loaded')",timeout=30000)
                before=page.evaluate('() => window.zoeStudio.exportProject().character')
                if before!=IDENTITY: raise ValueError('studio identity mismatch')
                for i in range(81):
                    encoded=page.evaluate(FRAME,i)
                    (folder/f'frame-{i:03}.png').write_bytes(base64.b64decode(encoded,validate=True))
                after=page.evaluate('() => window.zoeStudio.exportProject().character')
                if after!=before: raise RuntimeError('studio identity changed during capture')
            finally:
                browser.close()
        staged=folder/'preview.mp4'
        subprocess.run([ffmpeg,'-v','error','-nostdin','-framerate','24','-i',str(folder/'frame-%03d.png'),'-frames:v','81','-c:v','libx264','-pix_fmt','yuv420p','-threads','1',str(staged)],check=True,capture_output=True,timeout=120)
        metadata=validate_video_artifact(staged,width=700,height=1000,fps=24,expected_frames=81)
        variation=inspect_frame_variation(staged,expected_frames=81)
        if hashlib.sha256(source.read_bytes()).hexdigest()!=STUDIO_SHA256:
            raise RuntimeError('studio source changed during capture')
        os.link(staged,target)
        metadata['path']=str(target)
    return {'kind':'studio_actor_preview','artifact':metadata,'frame_variation':variation,
            'studio_sha256':STUDIO_SHA256,'identity':before,'motion':'wave','wardrobe':'covered',
            'gpu_render':False,'production_v510_equivalence_verified':False,'visual_review_required':True}


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--chromium')
    a=p.parse_args();print(json.dumps(capture_studio(a.source,a.output,chromium=a.chromium),indent=2))

if __name__=='__main__':main()
