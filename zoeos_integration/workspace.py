from dataclasses import dataclass,asdict,field
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,mimetypes

def _now(): return datetime.now(timezone.utc).isoformat()
@dataclass
class ProjectArtifact:
    artifact_id:str; relative_path:str; sha256:str; media_type:str
    producer_skill:str|None=None; source_execution_id:str|None=None; created_at:str=field(default_factory=_now)
class ProjectWorkspace:
    def __init__(self,root,project_id):
        self.root=Path(root); self.project_id=project_id; self.project_root=self.root/project_id
        self.manifest_path=self.project_root/"project.json"; self.project_root.mkdir(parents=True,exist_ok=True)
    def read_manifest(self):
        return {"project_id":self.project_id,"artifacts":[]} if not self.manifest_path.exists() else json.loads(self.manifest_path.read_text())
    def register_file(self,path,producer_skill=None,source_execution_id=None):
        p=Path(path)
        try: rel=p.resolve().relative_to(self.project_root.resolve()).as_posix()
        except ValueError: raise ValueError("artifact_outside_project_workspace")
        sha=hashlib.sha256(p.read_bytes()).hexdigest()
        a=ProjectArtifact("art_"+sha[:20],rel,sha,mimetypes.guess_type(p.name)[0] or "application/octet-stream",producer_skill,source_execution_id)
        m=self.read_manifest(); by={x["artifact_id"]:x for x in m["artifacts"]}; by[a.artifact_id]=asdict(a)
        m["artifacts"]=[by[k] for k in sorted(by)]; m["updated_at"]=_now(); self.manifest_path.write_text(json.dumps(m,indent=2)+"\n")
        return a
    def verify_artifacts(self):
        problems=[]
        for x in self.read_manifest()["artifacts"]:
            p=self.project_root/x["relative_path"]
            if not p.exists(): problems.append({"artifact_id":x["artifact_id"],"reason":"missing"}); continue
            if hashlib.sha256(p.read_bytes()).hexdigest()!=x["sha256"]: problems.append({"artifact_id":x["artifact_id"],"reason":"sha256_mismatch"})
        return {"ok":not problems,"problems":problems}
