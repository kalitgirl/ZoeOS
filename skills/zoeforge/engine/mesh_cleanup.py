from pathlib import Path
import json

def clean_glb(src, dst, report_path=None, min_area_ratio=0.015):
    src, dst = Path(src), Path(dst)
    r={"schema":"kaliforge3d.cleanup.v0.6","ok":False,"input":str(src),"output":str(dst),"removed":0,"kept":0,"errors":[],"warnings":[]}
    if not src.exists():
        r["errors"].append("Input GLB missing"); return _done(r,report_path)
    try:
        import trimesh
        scene=trimesh.load(src,force="scene")
        items=list(scene.geometry.items())
        area=sum(float(getattr(g,"area",0)) for _,g in items) or 1.0
        kept=[]; removed=[]
        for name,g in items:
            ratio=float(getattr(g,"area",0))/area
            (kept if ratio>=min_area_ratio else removed).append((name,g.copy() if ratio>=min_area_ratio else ratio))
        if not kept:
            r["errors"].append("Cleanup would remove all geometry"); return _done(r,report_path)
        out=trimesh.Scene()
        for name,g in kept:
            try: g.remove_unreferenced_vertices()
            except Exception: pass
            try: g.fix_normals()
            except Exception: pass
            out.add_geometry(g,node_name=name,geom_name=name)
        dst.parent.mkdir(parents=True,exist_ok=True); out.export(dst)
        r.update(ok=dst.exists() and dst.stat().st_size>4096, removed=len(removed), kept=len(kept))
        if not r["ok"]: r["errors"].append("Cleaned GLB write failed")
    except Exception as e: r["errors"].append(str(e))
    return _done(r,report_path)

def _done(r,p):
    if p: Path(p).write_text(json.dumps(r,indent=2))
    return r
