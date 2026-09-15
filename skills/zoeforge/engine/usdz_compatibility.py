from __future__ import annotations
from pathlib import Path
import json

def build_usdz_compatibility_report(glb_path: str | Path, report_path: str | Path | None=None):
    glb_path=Path(glb_path)
    report={
        "schema":"kaliforge3d.usdzcompat.v0.8",
        "model":str(glb_path),
        "ok":False,
        "checks":{},
        "warnings":[],
        "errors":[]
    }
    if not glb_path.exists():
        report["errors"].append("Model does not exist.")
        return _finish(report,report_path)

    try:
        from pygltflib import GLTF2
        gltf=GLTF2().load_binary(str(glb_path))
        report["checks"]["meshes"]=len(gltf.meshes or [])
        report["checks"]["skins"]=len(gltf.skins or [])
        report["checks"]["animations"]=len(gltf.animations or [])
        report["checks"]["materials"]=len(gltf.materials or [])
        report["checks"]["textures"]=len(gltf.textures or [])
        report["checks"]["images"]=len(gltf.images or [])

        morph_targets=0
        target_names=[]
        for mesh in gltf.meshes or []:
            extras=getattr(mesh,"extras",None)
            if isinstance(extras,dict):
                names=extras.get("targetNames") or []
                target_names.extend(names)
            for prim in mesh.primitives or []:
                morph_targets += len(prim.targets or [])

        report["checks"]["morph_target_sets"]=morph_targets
        report["checks"]["morph_target_names"]=target_names

        if report["checks"]["meshes"]<1:
            report["errors"].append("No mesh.")
        if report["checks"]["materials"]<1:
            report["warnings"].append("No materials detected.")
        if report["checks"]["skins"]<1:
            report["warnings"].append("No skin/rig detected; USDZ will be static.")
        if report["checks"]["animations"]<1:
            report["warnings"].append("No animation clips embedded.")
        if report["checks"]["textures"]<1:
            report["warnings"].append("No texture objects found.")

        # ARKit facial support is optional, but report coverage.
        try:
            from arkit_blendshapes import build_arkit_map
            ar=build_arkit_map(target_names)
            report["checks"]["arkit_coverage"]=ar["coverage"]
            report["checks"]["arkit_mapped_count"]=ar["mapped_count"]
            if ar["coverage"] < .5:
                report["warnings"].append("Low ARKit facial blend-shape coverage.")
        except Exception as e:
            report["warnings"].append(f"ARKit mapping check unavailable: {e}")

        report["ok"]=not report["errors"]
    except Exception as e:
        report["errors"].append(str(e))

    return _finish(report,report_path)

def _finish(report,report_path):
    if report_path:
        Path(report_path).write_text(json.dumps(report,indent=2))
    return report
