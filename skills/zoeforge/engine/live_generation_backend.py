from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import base64, json, mimetypes, os, subprocess, sys, shutil

@dataclass
class LiveGenerationResult:
    ok: bool
    backend: str
    stage: str
    model_path: str|None=None
    message: str=""
    attempts: list|None=None
    details: dict|None=None

class LiveHunyuanRunner:
    name="hunyuan3d-2mv-live"
    PROFILES=[
        {"name":"quality","steps":30,"octree":380,"chunks":20000},
        {"name":"balanced","steps":24,"octree":320,"chunks":16000},
        {"name":"low_vram","steps":18,"octree":256,"chunks":8000},
    ]

    def mode(self):
        if os.getenv("KALIFORGE3D_LIVE_BACKEND_URL"): return "local_http"
        if os.getenv("KALIFORGE3D_HUNYUAN_REPO"): return "local_process"
        return "unconfigured"

    def preflight(self):
        mode=self.mode(); out={"mode":mode}
        if mode=="local_http":
            import urllib.request
            out["url"]=os.getenv("KALIFORGE3D_LIVE_BACKEND_URL")
            headers={}
            token=os.getenv("KALIFORGE3D_WORKER_TOKEN")
            if token: headers["Authorization"]=f"Bearer {token}"
            req=urllib.request.Request(out["url"].rstrip("/")+"/health",headers=headers)
            try:
                with urllib.request.urlopen(req,timeout=8) as r:
                    health=json.loads(r.read().decode())
                out["worker"]=health; out["ok"]=bool(health.get("ok"))
            except Exception as e:
                out["ok"]=False; out["message"]=f"ZoeForge GPU worker unavailable: {e}"
            return out
        if mode=="local_process":
            repo=Path(os.environ["KALIFORGE3D_HUNYUAN_REPO"]); out["repo"]=str(repo); out["repo_exists"]=repo.exists()
            try:
                import torch
                out["torch"]=torch.__version__; out["cuda"]=bool(torch.cuda.is_available())
                if torch.cuda.is_available():
                    out["gpu"]=torch.cuda.get_device_name(0); out["vram_gb"]=round(torch.cuda.get_device_properties(0).total_memory/1024**3,2)
            except Exception as e: out["torch_error"]=str(e)
            out["ok"]=bool(out.get("repo_exists") and out.get("cuda")); return out
        return {"ok":False,"mode":"unconfigured","message":"Configure KALIFORGE3D_HUNYUAN_REPO or KALIFORGE3D_LIVE_BACKEND_URL."}

    def _route(self,fusion):
        by={v["role"]:v["image"] for v in fusion.get("views",[])}; routed={}
        for r in ("front","back"):
            if r in by: routed[r]=by[r]
        if "side" in by: routed["left"]=by["side"]
        if "three_quarter" in by: routed["three_quarter_reference"]=by["three_quarter"]
        return routed

    def generate(self,fusion_manifest_path,output_dir):
        pre=self.preflight()
        if not pre.get("ok"): return LiveGenerationResult(False,self.name,"preflight",message=pre.get("message","preflight failed"),details=pre)
        fusion=json.loads(Path(fusion_manifest_path).read_text()); out=Path(output_dir); out.mkdir(parents=True,exist_ok=True)
        return self._generate_local(fusion,out) if pre["mode"]=="local_process" else self._generate_http(fusion,out)

    def _generate_local(self,fusion,out):
        routed=self._route(fusion); attempts=[]; repo=Path(os.environ["KALIFORGE3D_HUNYUAN_REPO"]); runner=Path(__file__).with_name("run_hunyuan3d_2mv.py")
        for p in self.PROFILES:
            req={"backend":self.name,"model_id":"tencent/Hunyuan3D-2mv","subfolder":"hunyuan3d-dit-v2-mv","views":routed,"profile":p["name"],"num_inference_steps":p["steps"],"octree_resolution":p["octree"],"num_chunks":p["chunks"],"seed":12345,"output_glb":str((out/"character_raw.glb").resolve())}
            rp=out/f"live_request_{p['name']}.json"; rp.write_text(json.dumps(req,indent=2))
            pr=subprocess.run([sys.executable,str(runner),str(rp)],cwd=str(repo),capture_output=True,text=True)
            log=out/f"live_{p['name']}.log"; log.write_text((pr.stdout or "")+"\n--- STDERR ---\n"+(pr.stderr or ""))
            model=out/"character_raw.glb"; attempts.append({"profile":p["name"],"returncode":pr.returncode,"model_exists":model.exists(),"log":str(log)})
            if pr.returncode==0 and model.exists() and model.stat().st_size>4096:
                return LiveGenerationResult(True,self.name,"generation",str(model),f"Generated with {p['name']}",attempts,{"routed_views":routed})
        return LiveGenerationResult(False,self.name,"generation",message="All generation profiles failed.",attempts=attempts,details={"routed_views":routed})

    def _generate_http(self,fusion,out):
        import urllib.request
        url=os.environ["KALIFORGE3D_LIVE_BACKEND_URL"].rstrip("/")+"/generate"
        encoded={}
        for role,value in self._route(fusion).items():
            path=Path(value)
            if not path.is_file():
                return LiveGenerationResult(False,self.name,"http_generation",message=f"View missing: {role}",details={"path":str(path)})
            encoded[role]={
                "filename":path.name,
                "mime_type":mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                "content_base64":base64.b64encode(path.read_bytes()).decode("ascii")
            }
        payload={"schema":"kaliforge3d.live_request.v1.1","subject_count":1,"strict_one_character":True,"views":encoded,"profiles":self.PROFILES}
        headers={"Content-Type":"application/json"}
        token=os.getenv("KALIFORGE3D_WORKER_TOKEN")
        if token: headers["Authorization"]=f"Bearer {token}"
        req=urllib.request.Request(url,data=json.dumps(payload).encode(),headers=headers,method="POST")
        try:
            with urllib.request.urlopen(req,timeout=3600) as r: body=json.loads(r.read().decode())
        except Exception as e:
            return LiveGenerationResult(False,self.name,"http_generation",message=str(e),details={"url":url})
        model_base64=body.get("model_base64")
        if model_base64:
            try:
                dst=out/"character_raw.glb"; dst.write_bytes(base64.b64decode(model_base64,validate=True))
            except Exception as e:
                return LiveGenerationResult(False,self.name,"http_generation",message=f"Invalid worker model payload: {e}",details={"url":url})
            if dst.exists() and dst.stat().st_size>4096:
                body.pop("model_base64",None)
                return LiveGenerationResult(True,self.name,"http_generation",str(dst),"Private GPU worker returned GLB.",body.get("attempts",[]),body)
        mp=body.get("model_path")
        if mp and Path(mp).exists():
            dst=out/"character_raw.glb"; shutil.copyfile(mp,dst) if Path(mp).resolve()!=dst.resolve() else None
            return LiveGenerationResult(True,self.name,"http_generation",str(dst),"Local GPU worker returned GLB.",body.get("attempts",[]),body)
        return LiveGenerationResult(False,self.name,"http_generation",message="No accessible model_path returned.",details=body)
