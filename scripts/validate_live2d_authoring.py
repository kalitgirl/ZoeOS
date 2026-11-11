"""Validate Zoe's draft authoring format and its actual artwork artifacts.

This checks the custom ZoeOS preview package; it does not validate or export a
Cubism project. PSD decoding is a test/authoring dependency, not a GUI runtime
dependency.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

from PIL import Image, ImageChops


PROJECT_ROOT = Path(__file__).resolve().parents[1]
EFFECT_DEFAULTS = {"rotation": 0, "translate_x": 0, "translate_y": 0,
                   "scale_x": 1, "scale_y": 1, "opacity": 1}


class AuthoringValidationError(ValueError):
    """The authoring package does not match its advertised artifacts."""


def require(condition, message):
    if not condition:
        raise AuthoringValidationError(message)


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def unique_records(records, label):
    require(isinstance(records, list) and records, f"{label} must be a nonempty list")
    indexed = {}
    names = set()
    for record in records:
        require(isinstance(record, dict), f"{label} entry must be an object")
        identity, name = record.get("id"), record.get("name")
        require(isinstance(identity, str) and bool(re.fullmatch(r"[A-Za-z0-9_-]+", identity)),
                f"invalid {label} ID")
        require(identity not in indexed, f"duplicate {label} ID: {identity}")
        require(isinstance(name, str) and name.strip() and name not in names,
                f"missing or duplicate {label} name: {identity}")
        indexed[identity] = record
        names.add(name)
    return indexed


def resolve_source(snapshot, source_path):
    value = snapshot
    for field in source_path.split("."):
        require(isinstance(value, dict) and field in value,
                f"unresolved semantic source: {source_path}")
        value = value[field]
    require(finite(value), f"semantic source must be a finite scalar: {source_path}")
    return value


def semantic_snapshots(project_root=PROJECT_ROOT):
    """Sample the real shipped motion/pose generators without provider calls."""
    program = """
const motion = require('./zoeos_ui/web/room-motion.js').createMotion();
const gait = require('./zoeos_ui/web/gait-pose.js').createGait();
const snapshots = [{motion: motion.snapshot(), pose: gait.snapshot()}];
motion.moveTo({id: 1, destination: {x: .7, depth: .4, gait: 'walk'}});
for (let i = 0; i < 90; i++) {
  const m = motion.update(1 / 60);
  const pose = gait.update(1 / 60, m);
  if (i % 15 === 0) snapshots.push({motion: m, pose});
}
process.stdout.write(JSON.stringify(snapshots));
"""
    result = subprocess.run(["node", "-e", program], cwd=project_root, check=True,
                            capture_output=True, text=True, timeout=15)
    return json.loads(result.stdout)


def validate_structure(package, snapshots=None):
    require(package.get("schema_version") == 1, "unsupported authoring schema")
    require(package.get("model_id") and package.get("name"), "missing model identity")
    require(package.get("status") == "authoring_draft", "draft must retain authoring status")
    require("compiled_model" in package and package["compiled_model"] is None,
            "draft must not claim a compiled Cubism model")
    canvas = package.get("canvas", {})
    width, height = canvas.get("width"), canvas.get("height")
    require(all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in (width, height)),
            "invalid canvas dimensions")
    layers = unique_records(package.get("layers"), "layer")
    deformers = unique_records(package.get("deformers"), "deformer")
    parameters = unique_records(package.get("parameters"), "parameter")
    draw_orders = set()
    for identity, deformer in deformers.items():
        require(deformer.get("type") in {"rotation", "warp"}, f"invalid deformer type: {identity}")
        pivot = deformer.get("pivot")
        require(isinstance(pivot, list) and len(pivot) == 2 and all(finite(v) for v in pivot),
                f"invalid deformer pivot: {identity}")
        require(0 <= pivot[0] <= width and 0 <= pivot[1] <= height,
                f"deformer pivot outside canvas: {identity}")
        visited = {identity}
        require("parent" in deformer, f"deformer parent is missing: {identity}")
        parent = deformer["parent"]
        while parent is not None:
            require(parent in deformers, f"unknown deformer parent: {identity}")
            require(parent not in visited, f"deformer hierarchy cycle: {identity}")
            visited.add(parent)
            require("parent" in deformers[parent], f"deformer parent is missing: {parent}")
            parent = deformers[parent]["parent"]
    require(sum(d["parent"] is None for d in deformers.values()) == 1,
            "deformer hierarchy must have one root")
    for identity, layer in layers.items():
        require(layer.get("part"), f"layer semantic part is missing: {identity}")
        require(layer.get("deformer_id") in deformers, f"unknown layer deformer: {identity}")
        order = layer.get("draw_order")
        require(finite(order) and order not in draw_orders, f"invalid or duplicate draw order: {identity}")
        draw_orders.add(order)
        require(isinstance(layer.get("source_asset_ids"), list) and layer["source_asset_ids"],
                f"layer source provenance is missing: {identity}")
        bounds = layer.get("bounds")
        require(isinstance(bounds, list) and len(bounds) == 4 and all(finite(v) for v in bounds),
                f"invalid layer bounds: {identity}")
        x, y, w, h = bounds
        require(x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= width and y + h <= height,
                f"layer bounds outside canvas: {identity}")
        mesh = layer.get("mesh", {})
        vertices, triangles = mesh.get("vertices"), mesh.get("triangles")
        require(isinstance(vertices, list) and len(vertices) >= 3,
                f"missing mesh vertices: {identity}")
        for point in vertices:
            require(isinstance(point, list) and len(point) == 2 and all(finite(v) for v in point),
                    f"invalid mesh vertex: {identity}")
            require(x <= point[0] <= x + w and y <= point[1] <= y + h,
                    f"mesh vertex outside layer bounds: {identity}")
        require(isinstance(triangles, list) and triangles, f"missing mesh triangles: {identity}")
        signs, used = set(), set()
        for triangle in triangles:
            require(isinstance(triangle, list) and len(triangle) == 3 and len(set(triangle)) == 3,
                    f"invalid mesh triangle: {identity}")
            require(all(isinstance(i, int) and not isinstance(i, bool) and 0 <= i < len(vertices)
                        for i in triangle), f"mesh triangle index out of range: {identity}")
            a, b, c = (vertices[i] for i in triangle)
            area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            require(abs(area) > 1e-9, f"degenerate mesh triangle: {identity}")
            signs.add(area > 0)
            used.update(triangle)
        require(len(signs) == 1, f"inconsistent mesh winding: {identity}")
        require(len(used) == len(vertices), f"unreferenced mesh vertex: {identity}")
    for identity, parameter in parameters.items():
        low, high, default = (parameter.get(field) for field in ("min", "max", "default"))
        require(all(finite(v) for v in (low, high, default)) and low < high and low <= default <= high,
                f"invalid parameter range: {identity}")
        require(finite(parameter.get("step")) and parameter["step"] > 0,
                f"invalid parameter step: {identity}")
        source = parameter.get("source")
        if source is not None:
            require(isinstance(source, dict) and isinstance(source.get("path"), str)
                    and bool(re.fullmatch(r"(?:motion|pose)(?:\.[A-Za-z][A-Za-z0-9_]*)+", source["path"]))
                    and finite(source.get("scale")) and finite(source.get("offset")),
                    f"invalid semantic binding: {identity}")
            if snapshots is not None:
                for snapshot in snapshots:
                    resolve_source(snapshot, source["path"])
        keys = parameter.get("keyforms")
        require(isinstance(keys, list) and len(keys) >= 2, f"missing parameter keyforms: {identity}")
        values = []
        for key in keys:
            value, effects = key.get("value"), key.get("effects")
            require(finite(value) and low <= value <= high and value not in values,
                    f"invalid keyform value: {identity}")
            values.append(value)
            require(isinstance(effects, list), f"invalid keyform effects: {identity}")
            targets = set()
            for effect in effects:
                target = effect.get("deformer_id")
                require(target in deformers and target not in targets,
                        f"invalid keyform deformer: {identity}")
                targets.add(target)
                require(set(effect) <= {"deformer_id", *EFFECT_DEFAULTS},
                        f"unsupported keyform effect: {identity}")
                require(all(finite(v) for field, v in effect.items() if field != "deformer_id"),
                        f"nonfinite keyform effect: {identity}")
                require(effect.get("scale_x", 1) > 0 and effect.get("scale_y", 1) > 0,
                        f"nonpositive keyform scale: {identity}")
                require(0 <= effect.get("opacity", 1) <= 1,
                        f"keyform opacity out of range: {identity}")
                if abs(value - default) < 1e-9:
                    require(all(abs(effect.get(field, neutral) - neutral) < 1e-9
                                for field, neutral in EFFECT_DEFAULTS.items()),
                            f"default keyform changes neutral artwork: {identity}")
        require(all(any(abs(value - expected) < 1e-9 for value in values)
                    for expected in (low, high, default)),
                f"keyforms must cover limits and neutral default: {identity}")
    return {"layers": len(layers), "deformers": len(deformers), "parameters": len(parameters),
            "compiled_model_ready": False}


def resolve_asset(url, project_root=PROJECT_ROOT, suffix=None):
    require(isinstance(url, str), "asset URL must be a string")
    parsed = urlsplit(url)
    require(not parsed.scheme and not parsed.netloc and not parsed.query and not parsed.fragment
            and parsed.path.startswith("/assets/live2d/zoe/"), "unsafe authoring asset URL")
    asset_root = (project_root / "zoeos_ui/assets/live2d/zoe").resolve()
    path = (project_root / "zoeos_ui" / parsed.path.lstrip("/")).resolve()
    require(asset_root in path.parents and (suffix is None or path.suffix == suffix),
            "authoring asset escapes its package")
    require(path.is_file(), f"missing authoring artifact: {path.name}")
    return path


def rgba_error(left, right):
    """Compare visible pixels; transparent hidden RGB has no compositing effect."""
    require(left.size == right.size, "artifact dimensions differ")
    left, right = left.convert("RGBA"), right.convert("RGBA")
    alpha_difference = max(ImageChops.difference(left.getchannel("A"), right.getchannel("A")).getextrema())
    left_rgb = ImageChops.multiply(left.convert("RGB"), left.getchannel("A").convert("RGB"))
    right_rgb = ImageChops.multiply(right.convert("RGB"), right.getchannel("A").convert("RGB"))
    rgb_difference = max(high for _, high in ImageChops.difference(left_rgb, right_rgb).getextrema())
    return max(alpha_difference, rgb_difference)


def validate_layer_artwork(package, project_root=PROJECT_ROOT):
    size = (package["canvas"]["width"], package["canvas"]["height"])
    images = {}
    composite = Image.new("RGBA", size)
    for layer in sorted(package["layers"], key=lambda item: item["draw_order"]):
        path = resolve_asset(layer["url"], project_root, ".png")
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            image.load()
            x, y, w, h = layer["bounds"]
            require(image.format == "PNG" and image.mode == "RGBA" and image.size == (w, h),
                    f"layer must be a cropped RGBA PNG matching its bounds: {layer['id']}")
            alpha = image.getchannel("A")
            require(alpha.getextrema()[0] == 0 and alpha.getextrema()[1] > 0,
                    f"layer has no cutout transparency or painted pixels: {layer['id']}")
            bounds = alpha.getbbox()
            require(bounds is not None, f"empty layer: {layer['id']}")
            if "sha256" in layer:
                require(hashlib.sha256(path.read_bytes()).hexdigest() == layer["sha256"],
                        f"layer checksum differs: {layer['id']}")
            aligned = Image.new("RGBA", size)
            aligned.paste(image, (x, y))
            images[layer["id"]] = aligned
            composite = Image.alpha_composite(composite, images[layer["id"]])
    return images, composite


def validate_provenance_and_artifacts(package, project_root=PROJECT_ROOT):
    sources = package.get("sources")
    require(isinstance(sources, list) and sources, "source records are missing")
    source_ids = set()
    for source in sources:
        identity = source.get("id")
        require(isinstance(identity, str) and identity and identity not in source_ids,
                "missing or duplicate source ID")
        source_ids.add(identity)
        file = source.get("file")
        require(isinstance(file, str) and not Path(file).is_absolute(), "unsafe source file")
        path = (project_root / file).resolve()
        require(project_root.resolve() in path.parents and path.is_file(), "source path escapes project or is missing")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == source.get("sha256"),
                f"source checksum differs: {identity}")
        if "crop" in source:
            crop = source["crop"]
            require(isinstance(crop, list) and len(crop) == 4
                    and all(isinstance(value, int) and not isinstance(value, bool) for value in crop),
                    f"invalid source crop: {identity}")
            x, y, w, h = crop
            with Image.open(path) as image:
                require(x >= 0 and y >= 0 and w > 0 and h > 0
                        and x + w <= image.width and y + h <= image.height,
                        f"source crop escapes image: {identity}")
            require((w, h) == (package["canvas"]["width"], package["canvas"]["height"]),
                    f"source crop differs from authoring canvas: {identity}")
    approved = json.loads((project_root / "zoeos_ui/assets/approved/registry.json").read_text(encoding="utf-8"))
    allowed_ids = source_ids | {asset["id"] for asset in approved["assets"]}
    for layer in package["layers"]:
        require(set(layer["source_asset_ids"]) <= allowed_ids,
                f"unknown layer source: {layer['id']}")
        require(layer.get("content_status") == "source_cutout",
                f"source cutout must describe its content status: {layer['id']}")
    artifacts = package.get("artifacts", {})
    paths = {}
    for kind, suffix in (("psd", ".psd"), ("composite", ".png")):
        artifact = artifacts.get(kind, {})
        path = resolve_asset(artifact.get("url"), project_root, suffix)
        require(hashlib.sha256(path.read_bytes()).hexdigest() == artifact.get("sha256"),
                f"{kind} checksum differs")
        paths[kind] = path
    return paths


def validate_psd(psd_path, package, images):
    from psd_tools import PSDImage

    psd = PSDImage.open(psd_path)
    require(psd.size == (package["canvas"]["width"], package["canvas"]["height"]),
            "PSD canvas differs from authoring canvas")
    # PSD storage order is bottom to top, matching compositing/draw order.
    expected = sorted(package["layers"], key=lambda layer: layer["draw_order"])
    actual = list(psd)
    require(len(actual) == len(expected), "PSD layer count differs")
    require([layer.name for layer in actual] == [layer["name"] for layer in expected],
            "PSD layer names/order differ from the manifest")
    for psd_layer, layer in zip(actual, expected):
        require(psd_layer.is_visible() and not psd_layer.is_group(),
                f"PSD layer is hidden or unexpectedly grouped: {layer['id']}")
        pixels = psd_layer.topil()
        require(pixels is not None, f"PSD layer has no decoded pixels: {layer['id']}")
        aligned = Image.new("RGBA", psd.size)
        aligned.paste(pixels.convert("RGBA"), (psd_layer.left, psd_layer.top))
        require(rgba_error(aligned, images[layer["id"]]) <= 1,
                f"PSD layer pixels differ from its PNG: {layer['id']}")
    return {"psd_layers_decoded": len(actual)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--psd", type=Path)
    args = parser.parse_args()
    package = json.loads(args.manifest.read_text(encoding="utf-8"))
    report = validate_structure(package, semantic_snapshots())
    paths = validate_provenance_and_artifacts(package)
    images, composite = validate_layer_artwork(package)
    report["decoded_layer_count"] = len(images)
    report["neutral_painted_bounds"] = composite.getchannel("A").getbbox()
    with Image.open(paths["composite"]) as neutral:
        require(rgba_error(composite, neutral) <= 1, "neutral composite differs from registered layer composition")
    report.update(validate_psd(args.psd or paths["psd"], package, images))
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
