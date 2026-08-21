from __future__ import annotations
import hashlib,json
from pathlib import PurePosixPath
class SelfInspectionSnapshotError(ValueError): pass
def _canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode('utf-8')
def _sha(v): return hashlib.sha256(_canonical(v)).hexdigest()
def _safe(path):
    raw=str(path or '').strip().replace('\\\\','/')
    if not raw: return None
    p=PurePosixPath(raw)
    if p.is_absolute() or '..' in p.parts: return None
    s=str(p)
    return None if s in ('','.') else s
class SelfInspectionSnapshotBuilder:
    MAX_FILES=512
    def build(self, observed_state, *, component_version):
        version=str(component_version or '').strip()
        if not version: raise SelfInspectionSnapshotError('component_version_required')
        state=dict(observed_state or {}); reasons=[]
        repo=str(state.get('repository_full_name') or '').strip(); branch=str(state.get('branch') or '').strip(); head=str(state.get('head_sha') or '').strip(); raw=list(state.get('files') or [])
        if not repo: reasons.append('repository_identity_required')
        if not branch: reasons.append('branch_required')
        if len(head)!=40: reasons.append('head_sha_required')
        if not raw: reasons.append('files_required')
        if len(raw)>self.MAX_FILES: reasons.append('file_limit_exceeded')
        files=[]; seen=set()
        for item in raw:
            row=dict(item or {}); path=_safe(row.get('path')); digest=str(row.get('sha256') or '').strip().lower(); size=row.get('bytes')
            if not path: reasons.append('unsafe_or_missing_path'); continue
            if path in seen: reasons.append('duplicate_path'); continue
            seen.add(path)
            if len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest): reasons.append('invalid_sha256:'+path); continue
            if not isinstance(size,int) or size<0: reasons.append('invalid_size:'+path); continue
            files.append({'path':path,'bytes':size,'sha256':digest})
        if reasons: raise SelfInspectionSnapshotError('|'.join(dict.fromkeys(reasons)))
        files.sort(key=lambda x:x['path'])
        out={'schema_version':1,'component_version':version,'record_kind':'zoeos_project_state_snapshot','repository_full_name':repo,'branch':branch,'head_sha':head,'working_tree_clean':state.get('working_tree_clean') is True,'file_count':len(files),'files':files,'inspection_only':True,'execution_authorized':False,'repository_mutation_authorized':False,'network_authorized':False,'project_command_authorized':False,'push_authorized':False,'merge_authorized':False,'release_authorized':False,'promotion_authorized':False}
        out['snapshot_fingerprint']=_sha(out); return out
    @staticmethod
    def verify(snapshot):
        v=dict(snapshot or {}); fp=str(v.get('snapshot_fingerprint') or ''); u=dict(v); u.pop('snapshot_fingerprint',None)
        if v.get('schema_version')!=1 or v.get('record_kind')!='zoeos_project_state_snapshot' or len(fp)!=64 or _sha(u)!=fp: return False
        if v.get('file_count')!=len(v.get('files') or []) or v.get('inspection_only') is not True: return False
        seen=set(); prev=None
        for row in v.get('files') or []:
            path=_safe(row.get('path')); digest=str(row.get('sha256') or '').strip().lower(); size=row.get('bytes')
            if not path or path in seen or (prev is not None and path<prev): return False
            if len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest): return False
            if not isinstance(size,int) or size<0: return False
            seen.add(path); prev=path
        return all(v.get(k) is False for k in ('execution_authorized','repository_mutation_authorized','network_authorized','project_command_authorized','push_authorized','merge_authorized','release_authorized','promotion_authorized'))
