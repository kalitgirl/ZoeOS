"""Direct, offline-capable local inference backend for Zoe ImageGen."""
from __future__ import annotations
from dataclasses import dataclass
import hashlib, importlib, json, os
from pathlib import Path
from typing import Any

class LocalBackendError(RuntimeError): pass

@dataclass(frozen=True)
class LocalModelConfig:
    model_path: str
    device: str = "auto"
    dtype: str = "auto"
    pipeline_class: str = "AutoPipelineForText2Image"
    local_files_only: bool = True
    ip_adapter_path: str | None = None
    ip_adapter_weight_name: str | None = None
    @classmethod
    def from_env(cls, env=None):
        env = env or os.environ
        model_path = env.get("ZOEIMAGEGEN_MODEL_PATH", "").strip()
        if not model_path: raise LocalBackendError("ZOEIMAGEGEN_MODEL_PATH is not configured")
        return cls(model_path=model_path, device=env.get("ZOEIMAGEGEN_DEVICE","auto").strip() or "auto", dtype=env.get("ZOEIMAGEGEN_DTYPE","auto").strip() or "auto", pipeline_class=env.get("ZOEIMAGEGEN_PIPELINE_CLASS","AutoPipelineForText2Image").strip() or "AutoPipelineForText2Image", local_files_only=env.get("ZOEIMAGEGEN_ALLOW_NETWORK","0").strip().lower() not in {"1","true","yes"}, ip_adapter_path=env.get("ZOEIMAGEGEN_IP_ADAPTER_PATH","").strip() or None, ip_adapter_weight_name=env.get("ZOEIMAGEGEN_IP_ADAPTER_WEIGHT","").strip() or None)
    def validate(self):
        path=Path(self.model_path).expanduser().resolve()
        if not path.exists(): raise LocalBackendError(f"local model path does not exist: {path}")
        if not path.is_dir(): raise LocalBackendError(f"local model path must be a directory: {path}")
        if self.ip_adapter_path:
            adapter=Path(self.ip_adapter_path).expanduser().resolve()
            if not adapter.exists(): raise LocalBackendError(f"local IP-Adapter path does not exist: {adapter}")
        return path
    def fingerprint(self):
        payload=json.dumps({"model_path":str(Path(self.model_path).expanduser()),"device":self.device,"dtype":self.dtype,"pipeline_class":self.pipeline_class,"local_files_only":self.local_files_only,"ip_adapter_path":str(Path(self.ip_adapter_path).expanduser()) if self.ip_adapter_path else None,"ip_adapter_weight_name":self.ip_adapter_weight_name},sort_keys=True,separators=(",",":")).encode()
        return hashlib.sha256(payload).hexdigest()

def dependency_status(): return {"torch":importlib.util.find_spec("torch") is not None,"diffusers":importlib.util.find_spec("diffusers") is not None,"PIL":importlib.util.find_spec("PIL") is not None}
def runtime_status(config=None):
    deps=dependency_status(); blockers=[]
    for key,name in (("torch","torch"),("diffusers","diffusers"),("PIL","Pillow")):
        if not deps[key]: blockers.append(f"python package '{name}' is not installed")
    if config is None:
        try: config=LocalModelConfig.from_env()
        except LocalBackendError as exc: blockers.append(str(exc)); config=None
    model_path=None; identity=False
    if config:
        model_path=str(Path(config.model_path).expanduser()); identity=bool(config.ip_adapter_path)
        try: config.validate()
        except LocalBackendError as exc: blockers.append(str(exc))
    return {"ready":not blockers,"offline_by_default":True,"dependencies":deps,"model_path":model_path,"identity_conditioning_configured":identity,"config_fingerprint_sha256":config.fingerprint() if config else None,"blockers":blockers}
def _resolve_device(torch, requested):
    if requested!="auto": return requested
    if getattr(torch.backends,"mps",None) and torch.backends.mps.is_available(): return "mps"
    if torch.cuda.is_available(): return "cuda"
    return "cpu"
def _resolve_dtype(torch,requested,device):
    mapping={"float32":torch.float32,"float16":torch.float16,"bfloat16":torch.bfloat16}
    if requested in mapping:return mapping[requested]
    if requested!="auto":raise LocalBackendError(f"unsupported dtype: {requested}")
    return torch.float16 if device in {"cuda","mps"} else torch.float32
def load_pipeline(config=None):
    config=config or LocalModelConfig.from_env(); model_path=config.validate(); status=runtime_status(config)
    if not status["ready"]: raise LocalBackendError("local image runtime is not ready: "+"; ".join(status["blockers"]))
    import torch,diffusers
    pipeline_type=getattr(diffusers,config.pipeline_class,None)
    if pipeline_type is None: raise LocalBackendError(f"diffusers has no pipeline class named {config.pipeline_class}")
    device=_resolve_device(torch,config.device); dtype=_resolve_dtype(torch,config.dtype,device)
    try:
        pipe=pipeline_type.from_pretrained(str(model_path),torch_dtype=dtype,local_files_only=config.local_files_only).to(device)
        if config.ip_adapter_path:
            if not hasattr(pipe,"load_ip_adapter"): raise LocalBackendError("selected local pipeline does not support IP-Adapter identity conditioning")
            kw={"local_files_only":config.local_files_only}
            if config.ip_adapter_weight_name:kw["weight_name"]=config.ip_adapter_weight_name
            pipe.load_ip_adapter(str(Path(config.ip_adapter_path).expanduser().resolve()),**kw)
    except LocalBackendError: raise
    except Exception as exc: raise LocalBackendError(f"failed to load local image model: {exc}") from exc
    return pipe,{"device":device,"dtype":str(dtype),"pipeline_class":config.pipeline_class,"model_path":str(model_path),"offline":config.local_files_only,"identity_conditioning":bool(config.ip_adapter_path),"config_fingerprint_sha256":config.fingerprint()}

def generate_text_to_image(prompt,*,width=1024,height=1024,negative_prompt=None,seed=None,count=1,identity_references=None,identity_reference=None,config=None):
    prompt=prompt.strip()
    if not prompt: raise LocalBackendError("prompt must not be empty")
    refs=list(identity_references or ([] if identity_reference is None else [identity_reference]))
    config=config or LocalModelConfig.from_env()
    if refs and not config.ip_adapter_path: raise LocalBackendError("identity reference requested but no local IP-Adapter is configured")
    pipe,metadata=load_pipeline(config); import torch
    generator=None
    if seed is not None: generator=torch.Generator(device="cpu" if metadata["device"]=="mps" else metadata["device"]).manual_seed(int(seed))
    kwargs={"prompt":prompt,"width":int(width),"height":int(height),"num_images_per_prompt":int(count)}
    if negative_prompt:kwargs["negative_prompt"]=negative_prompt
    if generator is not None:kwargs["generator"]=generator
    identity_meta=[]
    if refs:
        from PIL import Image
        images=[]; scales=[]
        for ref in refs:
            source=str(ref["source"]); scale=float(ref.get("fusion_weight",ref.get("strength",1.0)))
            try: images.append(Image.open(source).convert("RGB"))
            except Exception as exc: raise LocalBackendError(f"failed to load identity reference image: {exc}") from exc
            scales.append(scale); identity_meta.append({"source":source,"strength":float(ref.get("strength",1.0)),"fusion_weight":scale,"method":"ip_adapter"})
        if hasattr(pipe,"set_ip_adapter_scale"):
            try: pipe.set_ip_adapter_scale(scales if len(scales)>1 else scales[0])
            except Exception as exc: raise LocalBackendError(f"local pipeline rejected multi-reference IP-Adapter scales: {exc}") from exc
        kwargs["ip_adapter_image"]=images if len(images)>1 else images[0]
    try: result=pipe(**kwargs)
    except Exception as exc: raise LocalBackendError(f"local image generation failed: {exc}") from exc
    images=list(getattr(result,"images",[]) or [])
    if not images: raise LocalBackendError("local image pipeline returned no images")
    return {"ok":True,"images":images,"backend":"local_diffusers","seed":seed,"identity_conditioning":identity_meta,"runtime":metadata}
