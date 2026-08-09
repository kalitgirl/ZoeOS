from pathlib import Path
import json

def inspect_materials(glb, report_path=None):
    glb=Path(glb); r={"schema":"kaliforge3d.materials.v0.6","ok":False,"materials":0,"textures":0,"warnings":[],"errors":[]}
    if not glb.exists(): r["errors"].append("GLB missing"); return _done(r,report_path)
    try:
        import trimesh
        s=trimesh.load(glb,force="scene")
        for g in s.geometry.values():
            m=getattr(getattr(g,"visual",None),"material",None)
            if m is None: continue
            r["materials"]+=1
            for a in ("baseColorTexture","normalTexture","metallicRoughnessTexture","emissiveTexture"):
                if getattr(m,a,None) is not None: r["textures"]+=1
        if r["materials"]==0: r["warnings"].append("No materials detected")
        if r["textures"]==0: r["warnings"].append("No texture maps detected")
        r["ok"]=True
    except Exception as e: r["errors"].append(str(e))
    return _done(r,report_path)

def _done(r,p):
    if p: Path(p).write_text(json.dumps(r,indent=2))
    return r
