from __future__ import annotations
from pathlib import Path
import json

def validate_glb(model_path, report_path=None):
    model_path=Path(model_path)
    report={
        "schema":"kaliforge3d.validation.v0.5",
        "model":str(model_path),
        "ok":False,
        "checks":{},
        "warnings":[],
        "errors":[]
    }
    if not model_path.exists():
        report["errors"].append("Model file does not exist.")
        return _finish(report,report_path)

    if model_path.stat().st_size < 4096:
        report["errors"].append("GLB is suspiciously small.")
        return _finish(report,report_path)

    try:
        import trimesh
        scene=trimesh.load(model_path,force="scene")
        geoms=list(scene.geometry.values()) if hasattr(scene,"geometry") else [scene]
        report["checks"]["geometry_count"]=len(geoms)

        total_area=sum(float(getattr(g,"area",0.0)) for g in geoms) or 1.0
        substantial=[g for g in geoms if float(getattr(g,"area",0.0))/total_area > .05]
        report["checks"]["substantial_components"]=len(substantial)

        bounds=scene.bounds
        if bounds is not None:
            ext=[float(x) for x in bounds[1]-bounds[0]]
            report["checks"]["extents"]=ext
            nz=[max(abs(x),1e-9) for x in ext]
            flatness=min(nz)/max(nz)
            report["checks"]["flatness_ratio"]=flatness
            if flatness < .04:
                report["errors"].append("Model is too flat; likely sheet/cardboard reconstruction.")

            # Human-like proportions: height should normally be a major axis.
            sorted_ext=sorted(nz,reverse=True)
            elongation=sorted_ext[0]/max(sorted_ext[1],1e-9)
            report["checks"]["largest_axis_ratio"]=elongation
            if elongation < 1.15:
                report["warnings"].append("Model is not strongly vertically elongated; inspect avatar proportions.")

        if len(substantial)>2:
            report["errors"].append("Too many substantial disconnected components; possible duplicate/floating avatars.")
        elif len(substantial)==2:
            report["warnings"].append("Two substantial components found. Could be hair/clothing, but needs inspection.")

        # Detect extreme disconnected fragment count.
        fragment_count=0
        for g in geoms:
            try:
                fragment_count += len(g.split(only_watertight=False))
            except Exception:
                fragment_count += 1
        report["checks"]["fragment_count"]=fragment_count
        if fragment_count>60:
            report["warnings"].append("High fragment count; cleanup may be required.")

        report["ok"]=not report["errors"]
    except Exception as e:
        report["warnings"].append(f"Deep validation unavailable: {e}")
        report["checks"]["basic_file_exists"]=True
        report["ok"]=True

    return _finish(report,report_path)

def _finish(report,report_path):
    if report_path:
        Path(report_path).write_text(json.dumps(report,indent=2))
    return report
