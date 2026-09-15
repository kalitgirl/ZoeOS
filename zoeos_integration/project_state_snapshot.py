from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json

SCHEMA_VERSION=1

@dataclass(frozen=True)
class SnapshotComparison:
    ok:bool
    changed:tuple[str,...]=()
    missing:tuple[str,...]=()
    added:tuple[str,...]=()
    def to_dict(self): return asdict(self)

class ProjectStateSnapshot:
    """Deterministic hash-only snapshot of ZoeOS control files."""
    def __init__(self,root):
        self.root=Path(root).resolve()

    def _safe_path(self,relative):
        rel=Path(str(relative))
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError("snapshot_path_escape")
        path=(self.root/rel).resolve()
        try:
            path.relative_to(self.root)
        except ValueError:
            raise ValueError("snapshot_path_escape")
        return path

    @staticmethod
    def _sha256(path):
        h=hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda:f.read(1024*1024),b""):
                h.update(chunk)
        return h.hexdigest()

    def capture(self,paths,*,system_version=None):
        normalized=sorted(dict.fromkeys(str(Path(p).as_posix()) for p in paths))
        files={}
        missing=[]
        for rel in normalized:
            path=self._safe_path(rel)
            if not path.exists() or not path.is_file():
                missing.append(rel); continue
            files[rel]={"sha256":self._sha256(path),"size":path.stat().st_size}
        material={
            "schema_version":SCHEMA_VERSION,
            "system_version":system_version,
            "files":files,
            "missing":missing,
        }
        fingerprint=hashlib.sha256(
            json.dumps(material,sort_keys=True,separators=(",",":")).encode()
        ).hexdigest()
        return {**material,"fingerprint":fingerprint}

    def compare(self,snapshot):
        expected=dict(snapshot.get("files") or {})
        changed=[];missing=[]
        for rel,meta in sorted(expected.items()):
            path=self._safe_path(rel)
            if not path.exists() or not path.is_file():
                missing.append(rel); continue
            if self._sha256(path)!=meta.get("sha256") or path.stat().st_size!=meta.get("size"):
                changed.append(rel)
        declared_missing=set(snapshot.get("missing") or [])
        added=[]
        for rel in sorted(declared_missing):
            path=self._safe_path(rel)
            if path.exists() and path.is_file():
                added.append(rel)
        return SnapshotComparison(
            not changed and not missing and not added,
            tuple(changed),tuple(missing),tuple(added)
        )

    @staticmethod
    def write(snapshot,path):
        path=Path(path)
        path.parent.mkdir(parents=True,exist_ok=True)
        payload=json.dumps(snapshot,sort_keys=True,indent=2)+"\n"
        tmp=path.with_suffix(path.suffix+".tmp")
        tmp.write_text(payload,encoding="utf-8")
        tmp.replace(path)
