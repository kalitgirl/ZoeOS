"""Zoe ImageGen local-first request planner and execution router.

v0.8 adds local Quality Intelligence: measurable reference-quality rejection,
quality-adjusted reference weighting, candidate ranking and deterministic
refinement plans. Semantic face/hand/anatomy/text defects remain fail-closed
until a real local semantic detector is installed.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from typing import Any, Iterable

MODES={"generate","edit","variation","inpaint","outpaint"}
REFERENCE_ROLES={"identity","subject","style","composition","content"}
OUTPUT_FORMATS={"png","jpeg","webp"}
QUALITY_LEVELS={"draft","standard","high","ultra"}
EDIT_PRESETS={"precise","repair","object_remove"}
BASE_PROVIDER_CAPABILITIES={
    "local":{"generate","seed","negative_prompt","multiple_images"},
    "openai":{"generate","edit","variation","reference","identity_reference","transparent_background","high_fidelity_input","multiple_images"},
}

class ImageGenRequestError(ValueError): pass
class NoCompatibleProviderError(RuntimeError): pass

@dataclass(frozen=True)
class ReferenceImage:
    source:str
    role:str="content"
    strength:float=1.0
    def normalized(self)->dict[str,Any]:
        source=self.source.strip(); role=self.role.strip().lower(); strength=float(self.strength)
        if not source: raise ImageGenRequestError("reference source must not be empty")
        if role not in REFERENCE_ROLES: raise ImageGenRequestError(f"unsupported reference role: {role}")
        if not 0.0<=strength<=1.0: raise ImageGenRequestError("reference strength must be between 0 and 1")
        return {"source":source,"role":role,"strength":strength}

@dataclass(frozen=True)
class ImageRequest:
    prompt:str
    mode:str="generate"
    width:int=1024
    height:int=1024
    count:int=1
    quality:str="standard"
    output_format:str="png"
    transparent_background:bool=False
    negative_prompt:str|None=None
    seed:int|None=None
    source_image:str|None=None
    mask_image:str|None=None
    references:tuple[ReferenceImage,...]=()
    edit_preset:str="precise"
    mask_feather:float=0.0
    mask_dilate:int=0
    def normalized(self)->dict[str,Any]:
        prompt=self.prompt.strip(); mode=self.mode.strip().lower(); quality=self.quality.strip().lower(); fmt=self.output_format.strip().lower()
        preset=self.edit_preset.strip().lower(); feather=float(self.mask_feather); dilate=int(self.mask_dilate)
        if not prompt: raise ImageGenRequestError("prompt must not be empty")
        if mode not in MODES: raise ImageGenRequestError(f"unsupported mode: {mode}")
        if quality not in QUALITY_LEVELS: raise ImageGenRequestError(f"unsupported quality: {quality}")
        if fmt not in OUTPUT_FORMATS: raise ImageGenRequestError(f"unsupported output format: {fmt}")
        if preset not in EDIT_PRESETS: raise ImageGenRequestError(f"unsupported edit preset: {preset}")
        if not 0.0<=feather<=64.0: raise ImageGenRequestError("mask feather radius must be between 0 and 64 pixels")
        if not 0<=dilate<=64: raise ImageGenRequestError("mask dilate radius must be between 0 and 64 pixels")
        if not(256<=int(self.width)<=4096 and 256<=int(self.height)<=4096): raise ImageGenRequestError("width and height must be between 256 and 4096")
        if not 1<=int(self.count)<=8: raise ImageGenRequestError("count must be between 1 and 8")
        if self.seed is not None and int(self.seed)<0: raise ImageGenRequestError("seed must be non-negative")
        source=self.source_image.strip() if self.source_image else None; mask=self.mask_image.strip() if self.mask_image else None
        if mode in {"edit","variation","inpaint","outpaint"} and not source: raise ImageGenRequestError(f"{mode} requires source_image")
        if mode=="inpaint" and not mask: raise ImageGenRequestError("inpaint requires mask_image")
        if mode=="outpaint" and mask: raise ImageGenRequestError("outpaint builds its mask automatically; mask_image must be omitted")
        if mask and not source: raise ImageGenRequestError("mask_image requires source_image")
        if mode not in {"inpaint","outpaint"} and (preset!="precise" or feather!=0.0 or dilate!=0): raise ImageGenRequestError("edit preset and mask controls are only valid for inpaint/outpaint")
        if mode!="inpaint" and preset=="object_remove": raise ImageGenRequestError("object_remove preset requires inpaint mode")
        return {"prompt":prompt,"mode":mode,"width":int(self.width),"height":int(self.height),"count":int(self.count),"quality":quality,"output_format":fmt,"transparent_background":bool(self.transparent_background),"negative_prompt":self.negative_prompt.strip() if self.negative_prompt else None,"seed":int(self.seed) if self.seed is not None else None,"source_image":source,"mask_image":mask,"references":[r.normalized() for r in self.references],"edit_preset":preset,"mask_feather":feather,"mask_dilate":dilate}

def canonical_json(value:dict[str,Any])->str: return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False)
def request_fingerprint(request:ImageRequest)->str: return hashlib.sha256(canonical_json(request.normalized()).encode()).hexdigest()

def required_capabilities(request:ImageRequest)->set[str]:
    data=request.normalized(); required={data["mode"]}
    if data["references"]:
        required.add("reference"); roles={item["role"] for item in data["references"]}; editing=data["mode"] in {"inpaint","outpaint","edit","variation"}
        if editing:
            required.add("reference_editing")
            if "identity" in roles: required.add("identity_edit_reference")
            if "style" in roles: required.add("style_edit_reference")
            if "composition" in roles: required.add("composition_edit_reference")
        else:
            if "identity" in roles: required.add("identity_reference")
            if "style" in roles: required.add("style_reference")
            if "composition" in roles: required.add("composition_reference")
    if data["transparent_background"]: required.add("transparent_background")
    if data["negative_prompt"]: required.add("negative_prompt")
    if data["seed"] is not None: required.add("seed")
    if data["count"]>1: required.add("multiple_images")
    return required

def provider_capabilities(provider:str,env:dict[str,str]|None=None)->set[str]:
    caps=set(BASE_PROVIDER_CAPABILITIES.get(provider,set())); env=env or os.environ
    if provider=="local":
        if env.get("ZOEIMAGEGEN_IP_ADAPTER_PATH","").strip(): caps.update({"reference","identity_reference"})
        if env.get("ZOEIMAGEGEN_STYLE_ADAPTER_PATH","").strip(): caps.update({"reference","style_reference"})
        if env.get("ZOEIMAGEGEN_CONTROLNET_PATH","").strip() and env.get("ZOEIMAGEGEN_CONTROLNET_PIPELINE_CLASS","").strip(): caps.update({"reference","composition_reference"})
        if env.get("ZOEIMAGEGEN_INPAINT_MODEL_PATH","").strip():
            caps.update({"inpaint","outpaint"})
            if env.get("ZOEIMAGEGEN_INPAINT_IP_ADAPTER_PATH","").strip(): caps.update({"reference","reference_editing","identity_edit_reference"})
            if env.get("ZOEIMAGEGEN_INPAINT_STYLE_ADAPTER_PATH","").strip(): caps.update({"reference","reference_editing","style_edit_reference"})
    return caps

def configured_providers(env:dict[str,str]|None=None)->list[str]:
    env=env or os.environ; providers=[]
    if env.get("ZOEIMAGEGEN_MODEL_PATH","").strip(): providers.append("local")
    if env.get("OPENAI_API_KEY","").strip(): providers.append("openai")
    return providers

def choose_provider(request:ImageRequest,providers:Iterable[str]|None=None,env:dict[str,str]|None=None)->str:
    candidates=list(providers if providers is not None else configured_providers(env)); needed=required_capabilities(request)
    for provider in candidates:
        if needed<=provider_capabilities(provider,env): return provider
    raise NoCompatibleProviderError("no configured image provider satisfies request capabilities: "+canonical_json({"required":sorted(needed),"configured":candidates}))

def plan_request(request:ImageRequest,providers:Iterable[str]|None=None,env:dict[str,str]|None=None)->dict[str,Any]:
    normalized=request.normalized(); fingerprint=request_fingerprint(request); needed=sorted(required_capabilities(request))
    try: provider=choose_provider(request,providers,env); ready=True; blocker=None
    except NoCompatibleProviderError as exc: provider=None; ready=False; blocker=str(exc)
    return {"ok":ready,"provider":provider,"request":normalized,"required_capabilities":needed,"fingerprint_sha256":fingerprint,"provenance":{"schema":"zoeos.imagegen.request.v8","fingerprint_sha256":fingerprint,"provider_selected":provider,"local_first":True,"quality_intelligence":"local_v1"},"blocker":blocker}

def _build_reference_plan(data:dict[str,Any],plan:dict[str,Any]):
    if not data["references"]: return None,None,None
    from .quality_intelligence import QualityIntelligenceError,evaluate_reference_files
    try: quality=evaluate_reference_files(data["references"])
    except QualityIntelligenceError as exc: return None,None,plan|{"ok":False,"blocker":f"reference quality check failed: {exc}"}
    requested_roles={r["role"] for r in data["references"]}; accepted_roles={r["role"] for r in quality["accepted"]}; missing=sorted(requested_roles-accepted_roles)
    if missing:
        return None,quality,plan|{"ok":False,"blocker":"all references rejected by local quality threshold for roles: "+", ".join(missing),"reference_quality":quality}
    adjusted=[{"source":r["source"],"role":r["role"],"strength":r["strength"]} for r in quality["accepted"]]
    from .reference_lock import ReferenceLockError,build_reference_lock_plan
    try: ref_plan=build_reference_lock_plan(adjusted)
    except ReferenceLockError as exc: return None,quality,plan|{"ok":False,"blocker":str(exc),"reference_quality":quality}
    return ref_plan,quality,None

def _attach_quality(result:dict[str,Any])->dict[str,Any]:
    from .quality_intelligence import QualityIntelligenceError,build_targeted_repair_plan,rank_candidate_images
    try:
        ranking=rank_candidate_images(result.get("images",[])); repair=build_targeted_repair_plan(ranking["selected_defects"])
    except QualityIntelligenceError as exc:
        result["quality_intelligence"]={"ok":False,"blocker":str(exc)}; return result
    result["quality_intelligence"]={"ok":True,"candidate_ranking":ranking,"refinement_plan":repair}
    result["selected_image_index"]=ranking["selected_index"]
    if result.get("images"): result["selected_image"]=result["images"][ranking["selected_index"]]
    return result

def _execute_generation(data:dict[str,Any],plan:dict[str,Any])->dict[str,Any]:
    reference_plan,reference_quality,error=_build_reference_plan(data,plan)
    if error: return error
    identity=[]; style=[]; composition=None
    if reference_plan:
        unsupported=[role for role,refs in reference_plan["other_roles"].items() if refs]
        if unsupported: return plan|{"ok":False,"blocker":"local Reference Lock v0.8 does not execute roles: "+", ".join(sorted(unsupported)),"reference_quality":reference_quality}
        identity=reference_plan["identity"]["fusion_inputs"]; style=reference_plan["style"]["fusion_inputs"]; composition=reference_plan["composition"]["primary"]
    from .local_backend import LocalBackendError,generate_text_to_image
    try: result=generate_text_to_image(data["prompt"],width=data["width"],height=data["height"],negative_prompt=data["negative_prompt"],seed=data["seed"],count=data["count"],identity_references=identity,style_references=style,composition_reference=composition)
    except LocalBackendError as exc: return plan|{"ok":False,"blocker":str(exc),"reference_quality":reference_quality}
    result=_attach_quality(result); result["request_fingerprint_sha256"]=plan["fingerprint_sha256"]; result["reference_lock"]=reference_plan; result["reference_quality"]=reference_quality
    q=result.get("quality_intelligence",{}); ranking=q.get("candidate_ranking",{}) if q.get("ok") else {}
    result["provenance"]=plan["provenance"]|{"backend":"local_diffusers","network_required":False,"reference_lock_fingerprint_sha256":reference_plan.get("fingerprint_sha256") if reference_plan else None,"reference_quality_fingerprint_sha256":reference_quality.get("fingerprint_sha256") if reference_quality else None,"identity_reference_count":len(identity),"style_reference_count":len(style),"composition_reference_used":bool(composition),"candidate_quality_fingerprint_sha256":ranking.get("fingerprint_sha256"),"selected_image_index":ranking.get("selected_index")}
    return result

def _execute_precision_edit(data:dict[str,Any],plan:dict[str,Any])->dict[str,Any]:
    from .precision_editor import PrecisionEditError,build_precision_edit_plan
    try: edit_plan=build_precision_edit_plan(mode=data["mode"],source_image=data["source_image"],mask_image=data["mask_image"],target_width=data["width"],target_height=data["height"],preset=data["edit_preset"],feather_radius=data["mask_feather"],dilate_radius=data["mask_dilate"])
    except PrecisionEditError as exc: return plan|{"ok":False,"blocker":str(exc)}
    reference_plan,reference_quality,error=_build_reference_plan(data,plan)
    if error: return error|{"precision_edit":edit_plan}
    identity_ref=None; style_ref=None
    if reference_plan:
        unsupported=[role for role,refs in reference_plan["other_roles"].items() if refs]
        if reference_plan["composition"]["primary"]: unsupported.append("composition")
        if unsupported: return plan|{"ok":False,"blocker":"Precision Editor v0.8 supports identity/style references only; unsupported roles: "+", ".join(sorted(set(unsupported))),"precision_edit":edit_plan,"reference_lock":reference_plan,"reference_quality":reference_quality}
        identity_ref=reference_plan["identity"]["primary"]; style_ref=reference_plan["style"]["primary"]
    from .local_backend import LocalBackendError,inpaint_image,outpaint_image
    common={"negative_prompt":data["negative_prompt"],"seed":data["seed"],"count":data["count"],"identity_reference":identity_ref,"style_reference":style_ref,"preset":data["edit_preset"],"feather_radius":data["mask_feather"],"dilate_radius":data["mask_dilate"]}
    try:
        if data["mode"]=="inpaint": result=inpaint_image(data["prompt"],source_image=data["source_image"],mask_image=data["mask_image"],**common)
        else: result=outpaint_image(data["prompt"],source_image=data["source_image"],target_width=data["width"],target_height=data["height"],**common)
    except LocalBackendError as exc: return plan|{"ok":False,"blocker":str(exc),"precision_edit":edit_plan,"reference_lock":reference_plan,"reference_quality":reference_quality}
    result=_attach_quality(result); result["request_fingerprint_sha256"]=plan["fingerprint_sha256"]; result["precision_edit"]=edit_plan; result["reference_lock"]=reference_plan; result["reference_quality"]=reference_quality
    q=result.get("quality_intelligence",{}); ranking=q.get("candidate_ranking",{}) if q.get("ok") else {}
    result["provenance"]=plan["provenance"]|{"backend":"local_diffusers_inpaint","network_required":False,"precision_edit_fingerprint_sha256":edit_plan["fingerprint_sha256"],"reference_lock_fingerprint_sha256":reference_plan.get("fingerprint_sha256") if reference_plan else None,"reference_quality_fingerprint_sha256":reference_quality.get("fingerprint_sha256") if reference_quality else None,"mask_semantics":edit_plan["mask_semantics"],"edit_preset":data["edit_preset"],"mask_controls_effective":edit_plan["controls"]["effective"],"editor_reference_fusion":"primary_per_role","identity_reference_used":bool(identity_ref),"style_reference_used":bool(style_ref),"secondary_identity_references_preserved":len(reference_plan["identity"]["secondary"]) if reference_plan else 0,"secondary_style_references_preserved":len(reference_plan["style"]["secondary"]) if reference_plan else 0,"candidate_quality_fingerprint_sha256":ranking.get("fingerprint_sha256"),"selected_image_index":ranking.get("selected_index")}
    return result

def execute_request(request:ImageRequest,providers:Iterable[str]|None=None)->dict[str,Any]:
    plan=plan_request(request,providers)
    if not plan["ok"]: return plan
    if plan["provider"]!="local": return plan|{"ok":False,"blocker":"hosted provider adapter is optional and not implemented in Zoe ImageGen v0.8"}
    data=request.normalized()
    if data["mode"]=="generate": return _execute_generation(data,plan)
    if data["mode"] in {"inpaint","outpaint"}: return _execute_precision_edit(data,plan)
    return plan|{"ok":False,"blocker":f"v0.8 local backend does not yet execute {data['mode']} mode"}

def main(payload:dict[str,Any]|None=None)->dict[str,Any]:
    payload=payload or {}; refs=tuple(ReferenceImage(str(item.get("source","")),str(item.get("role","content")),float(item.get("strength",1.0))) for item in payload.get("references",[]))
    request=ImageRequest(prompt=str(payload.get("prompt","")),mode=str(payload.get("mode","generate")),width=int(payload.get("width",1024)),height=int(payload.get("height",1024)),count=int(payload.get("count",1)),quality=str(payload.get("quality","standard")),output_format=str(payload.get("output_format","png")),transparent_background=bool(payload.get("transparent_background",False)),negative_prompt=payload.get("negative_prompt"),seed=payload.get("seed"),source_image=payload.get("source_image"),mask_image=payload.get("mask_image"),references=refs,edit_preset=str(payload.get("edit_preset","precise")),mask_feather=float(payload.get("mask_feather",0.0)),mask_dilate=int(payload.get("mask_dilate",0)))
    return execute_request(request) if bool(payload.get("execute",False)) else plan_request(request)
