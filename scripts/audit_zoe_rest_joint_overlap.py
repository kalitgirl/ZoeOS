#!/usr/bin/env python3
"""Audit exact source-layer alpha overlap around rest-pose joints, not gait quality."""
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO
from PIL import Image
import hashlib, json, math, argparse

BASE_HASH = "e4dcb6204c238d5ab2fabb79bdf193b71e153f4e21a5882ebab9f96476d8f7b4"
PREFIX = "Zoe_Base_2D_Rig/"
PAIRS = {
    "knee": ("upper_leg_screen", "lower_leg_screen"),
    "ankle": ("lower_leg_screen", "foot_screen"),
    "elbow": ("upper_arm_screen", "forearm_screen"),
    "wrist": ("forearm_screen", "hand_screen"),
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def audit(path: Path, radius=24):
    if not (8 <= radius <= 64):
        raise ValueError("radius must be 8-64 pixels")
    raw = Path(path).read_bytes()
    if sha(raw) != BASE_HASH:
        raise ValueError("Unexpected Zoe base source archive digest")
    with ZipFile(path) as z:
        manifest = json.loads(z.read(PREFIX + "layer_manifest.json"))
        if manifest.get("canvas") != [700, 1000] or len(manifest.get("layers", [])) != 17:
            raise ValueError("Unexpected Zoe source layer inventory")
        layers = {item["id"]: item for item in manifest["layers"]}
        images = {}
        for name, item in layers.items():
            content = z.read(PREFIX + item["alignedFile"])
            if sha(content) != item["pngSha256"]:
                raise ValueError("Aligned source PNG checksum mismatch: " + name)
            image = Image.open(BytesIO(content)).convert("RGBA")
            if image.size != (700, 1000):
                raise ValueError("Unexpected source canvas size")
            images[name] = image.getchannel("A")
    results = []
    for kind, pair in PAIRS.items():
        for side in ("left", "right"):
            first, second = (part + "_" + side for part in pair)
            a = layers[first]["rigPart"]["restB"]
            b = layers[second]["rigPart"]["restA"]
            if math.hypot(a[0]-b[0], a[1]-b[1]) > 3:
                raise ValueError("Joint authoring rest anchors disagree: " + kind + " " + side)
            cx, cy = (round((a[i] + b[i])/2) for i in (0,1))
            first_pixels = second_pixels = shared = missing = 0
            for y in range(max(0,cy-radius),min(1000,cy+radius+1)):
                for x in range(max(0,cx-radius),min(700,cx+radius+1)):
                    if (x-cx)**2+(y-cy)**2 > radius**2:
                        continue
                    av = images[first].getpixel((x,y)) >= 64
                    bv = images[second].getpixel((x,y)) >= 64
                    first_pixels += av
                    second_pixels += bv
                    shared += av and bv
                    missing += not (av or bv)
            union = first_pixels + second_pixels - shared
            results.append({
                "joint":kind, "side":side, "anchor_px":[cx,cy], "radius_px":radius,
                "upper_alpha_pixels":first_pixels,"lower_alpha_pixels":second_pixels,
                "overlap_pixels":shared, "union_pixels":union,
                "overlap_fraction_of_union":round(shared/union,4) if union else 0,
                "unoccupied_disk_pixels":missing, "has_shared_alpha_at_rest":shared > 0
            })
    return {
        "schema":"zoeos.rest-joint-coverage.v1", "source_sha256":BASE_HASH,
        "canvas_px":[700,1000], "alpha_threshold":64,
        "joint_region_radius_px":radius, "count":len(results),
        "all_joints_show_some_rest_overlap":all(x["has_shared_alpha_at_rest"] for x in results),
        "measurements":results,
        "limitations":[
            "Authoring pivots are estimates, not verified anatomical calibration.",
            "Rest alpha overlap does not prove seams remain hidden during animation.",
            "Background in the circular sampling region is not automatically a defect.",
            "Foot-contact drift must be measured from rendered animated frames."
        ]
    }

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--radius",type=int,default=24)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    result=json.dumps(audit(args.archive,args.radius),indent=2)+"\n"
    if args.output:
        args.output.write_text(result)
    print(result)
