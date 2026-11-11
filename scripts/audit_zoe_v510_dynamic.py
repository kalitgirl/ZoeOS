#!/usr/bin/env python3
"""Run an offline, rendered 24-frame v5.10 pose sweep against the owner's pinned ZIP.

This is an experimental seam-risk/ankle-proxy audit, NOT a world-space foot lock
or a production/avatar certification. Source artwork never leaves this computer.

Usage:
  python -m pip install playwright Pillow
  python -m playwright install chromium
  python scripts/audit_zoe_v510_dynamic.py ORIGINAL_V510.zip --output ./zoe-v510-audit
"""
from __future__ import annotations

import argparse
import base64
from io import BytesIO
import json
import math
from pathlib import Path

from import_zoe_rig_v510 import verify

JOINTS = ("kneeL", "kneeR", "ankleL", "ankleR", "elbowL", "elbowR", "wristL", "wristR")
EVAL_FRAME = r"""({pose,support}) => {
    // Only review the existing preview; never update the main ZoeOS renderer.
    Object.assign(vals,pose);
    draw();
    const feet={L:footForwardKinematics('L',vals),R:footForwardKinematics('R',vals)};
    const joints={};
    const radius=11;
    for (const name of ['kneeL','kneeR','ankleL','ankleR','elbowL','elbowR','wristL','wristR']){
      const p=inspectedJointPosition(name);
      const x=Math.round(p.x), y=Math.round(p.y);
      const left=Math.max(0,x-radius),top=Math.max(0,y-radius);
      const right=Math.min(c.width,x+radius+1),bottom=Math.min(c.height,y+radius+1);
      let count=0,opaque=0;
      if(right>left && bottom>top){
        const w=right-left,h=bottom-top;
        const pixels=ctx.getImageData(left,top,w,h).data;
        for(let yy=0;yy<h;yy++)for(let xx=0;xx<w;xx++){
          const gx=left+xx,gy=top+yy;
          if((gx-p.x)**2+(gy-p.y)**2>radius**2)continue;
          count++;
          if(pixels[(yy*w+xx)*4+3]>=64)opaque++;
        }
      }
      joints[name]={
        center_px:{x:Math.round(p.x*100)/100,y:Math.round(p.y*100)/100},
        center_alpha_coverage:count?Math.round(opaque/count*10000)/10000:0,
        sampled_px:count
      };
    }
    return {pose,support,feet,joints};
}"""

def sample(index: int, count: int = 24) -> tuple[dict, str]:
    if count < 16 or count > 96 or count % 8:
        raise ValueError("Frame count must be divisible by eight and between 16 and 96")
    if not 0 <= index < count:
        raise ValueError("Frame index outside sweep")
    phase=index/count
    cycle=math.sin(2*math.pi*phase)
    pose={
        "hl":round(-22*cycle,3),"hr":round(22*cycle,3),
        "kl":round(max(0,-cycle)*32,3),"kr":round(max(0,cycle)*32,3),
        "sl":round(14*cycle,3),"sr":round(-14*cycle,3),
        "el":round(max(0,cycle)*12,3),"er":round(max(0,-cycle)*12,3),
    }
    return pose, "L" if index < count//2 else "R"

def summary(frames: list[dict]) -> dict:
    if len(frames) < 16 or len(frames) % 2:
        raise ValueError("Expected an even, complete sweep of at least 16 frames")
    half=len(frames)//2
    deviations={}
    for group in (frames[:half],frames[half:]):
        side=group[0]["support"]
        if any(item["support"] != side for item in group):
            raise ValueError("Unexpected support grouping")
        start=group[0]["feet"][side]
        deviations[side]=round(max(math.hypot(f["feet"][side]["x"]-start["x"],
                                               f["feet"][side]["y"]-start["y"]) for f in group),2)
    coverage={name:round(min(f["joints"][name]["center_alpha_coverage"] for f in frames),4)
              for name in JOINTS}
    return {
        "max_unanchored_fk_ankle_shift_px_by_illustrative_support":deviations,
        "minimum_joint_center_alpha_coverage":coverage,
        "joint_centers_below_75pct_coverage":sorted(k for k,v in coverage.items() if v < .75),
        "visual_review_required":True,
        "production_avatar_approved":False,
    }

def run(archive: Path, output: Path, chromium: str | None = None, count: int = 24) -> dict:
    # Verify original owner source, predecessor and sprites; retain fixed CSS
    # as a deterministic, SHA-checked transformation. Do not stage the files.
    preview, provenance=verify(archive)
    from playwright.sync_api import sync_playwright
    from PIL import Image, ImageDraw

    output.mkdir(parents=True,exist_ok=True)
    collected=[]
    sample_images=[]
    browser_errors=[]
    with sync_playwright() as playwright:
        options={"headless":True,"args":["--disable-dev-shm-usage"]}
        if chromium:
            options["executable_path"]=chromium
        browser=playwright.chromium.launch(**options)
        try:
            page=browser.new_page(viewport={"width":1250,"height":1000},device_scale_factor=1)
            page.on("pageerror",lambda exc:browser_errors.append(str(exc)))
            # No browser navigation: the preview's 17 sprites are embedded data PNGs.
            page.set_content(preview.decode("utf-8"),wait_until="load",timeout=45000)
            page.wait_for_function("imgs.length===17 && imgs.every(i=>i.complete && i.naturalWidth>0)",
                                   timeout=30000)
            dimensions=page.evaluate("""() => ({pixel:[c.width,c.height],
                             css:[Math.round(c.getBoundingClientRect().width),
                                  Math.round(c.getBoundingClientRect().height)]})""")
            if dimensions != {"pixel":[700,1000],"css":[700,1000]}:
                raise ValueError(f"v510_layout_distortion: {dimensions}")
            # Disable developer overlay annotations while sampling joint alpha.
            page.evaluate("""() => {
              for(const name of ['showMesh','contactDebug','contactStabilizeDebug',
                                  'seamDebug','fullLegIKDebug','skeletonDebug']){
                const item=document.getElementById(name);
                if(item && item.type==='checkbox') item.checked=false;
              }
            }""")
            for i in range(count):
                pose,support=sample(i,count)
                result=page.evaluate(EVAL_FRAME,{"pose":pose,"support":support})
                result["index"]=i
                result["cycle_fraction"]=round(i/count,5)
                collected.append(result)
                if i%(count//8)==0:
                    encoded=page.evaluate("c.toDataURL('image/png')").partition(",")[2]
                    with Image.open(BytesIO(base64.b64decode(encoded))) as im:
                        sample_images.append((i,support,im.convert("RGB").copy()))
        finally:
            browser.close()

    if browser_errors:
        raise RuntimeError("v510_browser_errors: "+" | ".join(browser_errors[:3]))
    report={
        "schema":"zoeos.v510.dynamic-render-review.v1",
        "version":provenance["version"],
        "source_zip_sha256":provenance["source_zip_sha256"],
        "staged_html_sha256":provenance["staged_html_sha256"],
        "frames":len(collected),
        "canvas":dimensions,
        "sample_kind":"deterministic illustrative ANGLE sweep, not ZoeOS distance-driven gait",
        "measurements":summary(collected),
        "limitations":[
            "The raw kinematic ankle location is not a rendered sole-contact measurement.",
            "Support labels are illustrative test fixtures, not real ZoeOS contact flags.",
            "Joint-center alpha holes are risk indicators, not proof of a specific visible seam.",
            "This audit cannot certify the v5.10 rig as Zoe's active avatar."
        ],
        "samples":collected,
    }
    (output/"dynamic_pose_audit.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    image=Image.new("RGB",(1400,1060),"#f1eef6")
    pen=ImageDraw.Draw(image)
    for n,(index,support,frame) in enumerate(sample_images):
        frame.thumbnail((350,500))
        left=n%4*350
        top=n//4*530
        image.paste(frame,(left,top+22))
        pen.text((left+8,top+5),f"frame {index:02d} · illustrative support {support}",fill="#222222")
    image.save(output/"pose_sweep_contact_sheet.png")
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--output",type=Path,default=Path("zoe-v510-audit"))
    p.add_argument("--chromium",type=str,default=None)
    p.add_argument("--frames",type=int,default=24)
    args=p.parse_args()
    result=run(args.archive,args.output,args.chromium,args.frames)
    print(json.dumps({"report":str(args.output/"dynamic_pose_audit.json"),
                      "images":str(args.output/"pose_sweep_contact_sheet.png"),
                      "measurements":result["measurements"]},indent=2))
