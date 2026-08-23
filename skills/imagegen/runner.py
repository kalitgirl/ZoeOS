"""Zoe ImageGen request planner and local-first execution router. v0.4 adds weighted multi-reference identity fusion."""
from __future__ import annotations
from dataclasses import dataclass
import hashlib,json,os
from typing import Any,Iterable
MODES={"generate","edit","variation","inpaint","outpaint"}; REFERENCE_ROLES={"identity","subject","style","composition","content"}; OUTPUT_FORMATS={"png","jpeg","webp"}; QUALITY_LEVELS={"draft","standard","high","ultra"}
BASE_PROVIDER_CAPABILITIES={"local":{"generate","seed","negative_prompt","multiple_images"},"openai":{"generate","edit","variation","reference","identity_reference","transparent_background","high_fidelity_input","multiple_images"}}
class ImageGenRequestError(ValueError):pass
class NoCompatibleProviderError(RuntimeError):pass
@dataclass(frozen=True)
class ReferenceImage:
    source:str; role:str="content"; strength:float=1.0
    def normalized(self):
        source=self.source.strip(); role=self.role.strip().lower(); strength=float(self.strength)
        if not source:raise ImageGenRequestError("reference source must not be empty")
        if role not in REFERENCE_ROLES:raise ImageGenRequestError(f"unsupported reference role: {role}")
        if not 0<=strength<=1:raise ImageGenRequestError("reference strength must be between 0 and 1")
        return {"source":source,"role":role,"strength":strength}
@dataclass(frozen=True)
class ImageRequest:
    prompt:str; mode:str="generate"; width:int=1024; height:int=1024; count:int=1; quality:str="standard"; output_format:str="png"; transparent_background:bool=False; negative_prompt:str|None=None; seed:int|None=None; source_image:str|None=None; mask_image:str|None=None; references:tuple[ReferenceImage,...]=()
    def normalized(self):
        prompt=self.prompt.strip(); mode=self.mode.strip().lower(); quality=self.quality.strip().lower(); fmt=self.output_format.strip().lower()
        if not prompt:raise ImageGenRequestError("prompt must not be empty")
        if mode not in MODES:raise ImageGenRequestError(f"unsupported mode: {mode}")
        if quality not in QUALITY_LEVELS:raise ImageGenRequestError(f"unsupported quality: {quality}")
        if fmt not in OUTPUT_FORMATS:raise ImageGenRequestError(f"unsupported output format: {fmt}")
        if not(256<=int(self.width)<=4096 and 256<=int(self.height)<=4096):raise ImageGenRequestError("width and height must be between 256 and 4096")
        if not 1<=int(self.count)<=8:raise ImageGenRequestError("count must be between 1 and 8")
        if self.seed is not None and int(self.seed)<0:raise ImageGenRequestError("seed must be non-negative")
        source=self.source_image.strip() if self.source_image else None; mask=self.mask_image.strip() if self.mask_image else None
        if mode in {"edit","variation","inpaint","outpaint"} and not source:raise ImageGenRequestError(f"{mode} requires source_image")
        if mode=="inpaint" and not mask:raise ImageGenRequestError("inpaint requires mask_image")
        if mask and not source:raise ImageGenRequestError("mask_image requires source_image")
        return {"prompt":prompt,"mode":mode,"width":int(self.width),"height":int(self.height),"count":int(self.count),"quality":quality,"output_format":fmt,"transparent_background":bool(self.transparent_background),"negative_prompt":self.negative_prompt.strip() if self.negative_prompt else None,"seed":int(self.seed) if self.seed is not None else None,"source_image":source,"mask_image":mask,"references":[r.normalized() for r in self.references]}
def canonical_json(v):return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False)
def request_fingerprint(r):return hashlib.sha256(canonical_json(r.normalized()).encode()).hexdigest()
def required_capabilities(r):
    d=r.normalized(); required={d["mode"]}
    if d["references"]:
        required.add("reference"); roles={x["role"] for x in d["references"]}
        if "identity" in roles:required.add("identity_reference")
        if "style" in roles:required.add("style_reference")
        if "composition" in roles:required.add("composition_reference")
    if d["transparent_background"]:required.add("transparent_background")
    if d["negative_prompt"]:required.add("negative_prompt")
    if d["seed"] is not None:required.add("seed")
    if d["count"]>1:required.add("multiple_images")
    return required
def provider_capabilities(provider,env=None):
    caps=set(BASE_PROVIDER_CAPABILITIES.get(provider,set())); env=env or os.environ
    if provider=="local" and env.get("ZOEIMAGEGEN_IP_ADAPTER_PATH","").strip():caps.update({"reference","identity_reference"})
    return caps
def configured_providers(env=None):
    env=env or os.environ; p=[]
    if env.get("ZOEIMAGEGEN_MODEL_PATH","").strip():p.append("local")
    if env.get("OPENAI_API_KEY","").strip():p.append("openai")
    return p
def choose_provider(request,providers=None,env=None):
    candidates=list(providers if providers is not None else configured_providers(env)); needed=required_capabilities(request)
    for p in candidates:
        if needed<=provider_capabilities(p,env):return p
    raise NoCompatibleProviderError("no configured image provider satisfies request capabilities: "+canonical_json({"required":sorted(needed),"configured":candidates}))
def plan_request(request,providers=None,env=None):
    normalized=request.normalized(); fingerprint=request_fingerprint(request); needed=sorted(required_capabilities(request))
    try:provider=choose_provider(request,providers,env); ready=True; blocker=None
    except NoCompatibleProviderError as exc:provider=None; ready=False; blocker=str(exc)
    return {"ok":ready,"provider":provider,"request":normalized,"required_capabilities":needed,"fingerprint_sha256":fingerprint,"provenance":{"schema":"zoeos.imagegen.request.v4","fingerprint_sha256":fingerprint,"provider_selected":provider,"local_first":True},"blocker":blocker}
def execute_request(request,providers=None):
    plan=plan_request(request,providers)
    if not plan["ok"]:return plan
    if plan["provider"]=="local":
        data=request.normalized()
        if data["mode"]!="generate":plan["ok"]=False;plan["blocker"]="v0.4 local backend currently executes generation only";return plan
        reference_plan=None; fusion=[]
        if data["references"]:
            from .reference_lock import build_reference_lock_plan,ReferenceLockError
            try:reference_plan=build_reference_lock_plan(data["references"])
            except ReferenceLockError as exc:plan["ok"]=False;plan["blocker"]=str(exc);return plan
            unsupported=[role for role,refs in reference_plan["other_roles"].items() if refs]
            if unsupported:plan["ok"]=False;plan["blocker"]="local Reference Lock v0.4 executes identity references only; unsupported roles: "+", ".join(sorted(unsupported));return plan
            fusion=reference_plan["identity"]["fusion_inputs"]
        from .local_backend import generate_text_to_image
        result=generate_text_to_image(data["prompt"],width=data["width"],height=data["height"],negative_prompt=data["negative_prompt"],seed=data["seed"],count=data["count"],identity_references=fusion)
        result["request_fingerprint_sha256"]=plan["fingerprint_sha256"];result["reference_lock"]=reference_plan;result["provenance"]=plan["provenance"]|{"backend":"local_diffusers","network_required":False,"reference_lock_fingerprint_sha256":reference_plan.get("fingerprint_sha256") if reference_plan else None,"identity_reference_count":len(fusion)};return result
    plan["ok"]=False;plan["blocker"]="hosted provider adapter is optional and not implemented in Zoe ImageGen v0.4";return plan
def main(payload=None):
    payload=payload or {}; refs=tuple(ReferenceImage(str(x.get("source","")),str(x.get("role","content")),float(x.get("strength",1.0))) for x in payload.get("references",[])); request=ImageRequest(prompt=str(payload.get("prompt","")),mode=str(payload.get("mode","generate")),width=int(payload.get("width",1024)),height=int(payload.get("height",1024)),count=int(payload.get("count",1)),quality=str(payload.get("quality","standard")),output_format=str(payload.get("output_format","png")),transparent_background=bool(payload.get("transparent_background",False)),negative_prompt=payload.get("negative_prompt"),seed=payload.get("seed"),source_image=payload.get("source_image"),mask_image=payload.get("mask_image"),references=refs); return execute_request(request) if bool(payload.get("execute",False)) else plan_request(request)
