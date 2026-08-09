from pathlib import Path
import hashlib
class ProjectStateSnapshot:
    def __init__(self,root):self.root=Path(root)
    def create(self,paths):
        files={}
        for rel in sorted(set(paths)):
            p=self.root/rel
            files[rel]={"exists":p.exists(),"sha256":hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None}
        return {"schema_version":1,"files":files}
    @staticmethod
    def diff(old,new):
        changed=[]
        keys=sorted(set(old.get("files",{}))|set(new.get("files",{})))
        for k in keys:
            if old.get("files",{}).get(k)!=new.get("files",{}).get(k):changed.append(k)
        return changed
