from dataclasses import dataclass,asdict
from pathlib import Path
import json,re
ID_RE=re.compile(r"^[a-z][a-z0-9_]{1,63}$")
VALID_STATUS={"registered","experimental","disabled"}
@dataclass(frozen=True)
class SkillManifest:
    schema_version:int; skill_id:str; name:str; family:str; description:str; user_surface:str; status:str; independent_app:bool
    inputs:tuple[str,...]; outputs:tuple[str,...]; requires_internet:bool; permissions:tuple[str,...]; tests:tuple[str,...]
    entrypoint:str|None=None; dependencies:tuple[str,...]=(); metadata:dict|None=None
    def to_dict(self): return asdict(self)
class SkillManifestError(ValueError): pass
def validate_manifest(data,source="manifest"):
    e=[]
    if data.get("schema_version")!=2:e.append("schema_version_must_be_2")
    sid=str(data.get("skill_id") or "")
    if not ID_RE.fullmatch(sid):e.append("invalid_skill_id")
    for k in ("name","family","description"):
        if not str(data.get(k) or "").strip():e.append("missing_"+k)
    if data.get("user_surface")!="single_chatbox":e.append("user_surface_must_be_single_chatbox")
    if data.get("status") not in VALID_STATUS:e.append("invalid_status")
    if data.get("independent_app") is not False:e.append("independent_app_must_be_false")
    for k in ("inputs","outputs","permissions","tests"):
        if not isinstance(data.get(k),list):e.append(k+"_must_be_list")
    if not isinstance(data.get("requires_internet"),bool):e.append("requires_internet_must_be_bool")
    if not data.get("tests"):e.append("tests_required")
    if "dependencies" in data and not isinstance(data.get("dependencies"),list):e.append("dependencies_must_be_list")
    if e:raise SkillManifestError(source+":"+",".join(e))
    return SkillManifest(2,sid,data["name"],data["family"],data["description"],data["user_surface"],data["status"],False,
      tuple(data["inputs"]),tuple(data["outputs"]),data["requires_internet"],tuple(data["permissions"]),tuple(data["tests"]),
      data.get("entrypoint"),tuple(data.get("dependencies") or ()),data.get("metadata") or {})
def load_manifest(path):
    p=Path(path); return validate_manifest(json.loads(p.read_text()),str(p))
