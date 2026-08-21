from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,subprocess
class TestEvidenceBoundLocalCommitExecutorError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class TestEvidenceBoundLocalCommitExecutor:
    @staticmethod
    def _check(a,d):
        reasons=[]
        afp=str(a.get("commit_preparation_fingerprint") or ""); am=dict(a); am.pop("commit_preparation_fingerprint",None)
        if len(afp)!=64 or _h(_c(am))!=afp: reasons.append("commit_preparation_fingerprint_mismatch")
        dfp=str(d.get("required_test_evidence_fingerprint") or ""); dm=dict(d); dm.pop("required_test_evidence_fingerprint",None)
        if len(dfp)!=64 or _h(_c(dm))!=dfp: reasons.append("required_test_evidence_fingerprint_mismatch")
        if a.get("commit_scope")!="local_only" or d.get("commit_scope")!="local_only": reasons.append("commit_scope_must_be_local_only")
        if d.get("source_commit_preparation_fingerprint")!=afp: reasons.append("test_evidence_not_bound_to_commit_authorization")
        if str(d.get("candidate_id"))!=str(a.get("candidate_id")): reasons.append("candidate_id_mismatch")
        req=sorted(str(x) for x in (a.get("required_tests") or [])); ev=sorted(str(x.get("test_name")) for x in (d.get("verified_test_evidence") or []))
        if not req or req!=ev: reasons.append("required_test_names_mismatch")
        for x in d.get("verified_test_evidence") or []:
            if x.get("status")!="completed": reasons.append("test_not_completed")
            if x.get("conclusion")!="success": reasons.append("test_not_successful")
            if len(str(x.get("evidence_sha256") or ""))!=64: reasons.append("test_evidence_sha256_required")
        if str(d.get("rollback_plan") or "")!=str(a.get("rollback_plan") or ""): reasons.append("rollback_plan_mismatch")
        for k in ("local_commit_authorized_next","authorization_only"):
            if a.get(k) is not True: reasons.append(k+"_required")
        for k in ("required_test_set_exact","all_required_tests_completed","all_required_tests_successful","all_test_evidence_hashes_valid","local_commit_execution_permitted_next","evidence_gate_only"):
            if d.get(k) is not True: reasons.append(k+"_required")
        return tuple(dict.fromkeys(reasons))
    @staticmethod
    def _git(repo,*args,binary=False):
        p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=not binary)
        if p.returncode:
            e=p.stderr.decode(errors="replace") if binary else p.stderr
            raise TestEvidenceBoundLocalCommitExecutorError("git_command_failed:"+e.strip())
        return p.stdout
    @classmethod
    def _staged(cls,repo):
        ps=[x.strip() for x in cls._git(repo,"diff","--cached","--name-only","--diff-filter=A").splitlines() if x.strip()]
        return sorted(ps),{p:_h(cls._git(repo,"show",f":{p}",binary=True)) for p in ps}
    def execute(self,a,d,repository,*,commit_message,component_version):
        a=dict(a or {}); d=dict(d or {}); reasons=list(self._check(a,d)); repo=Path(repository).resolve()
        if not (repo/'.git').exists(): reasons.append('git_repository_required')
        if not str(commit_message).strip(): reasons.append('commit_message_required')
        if reasons: raise TestEvidenceBoundLocalCommitExecutorError('|'.join(reasons))
        paths,hashes=self._staged(repo); exp=sorted(a['exact_staged_paths'])
        if paths!=exp: raise TestEvidenceBoundLocalCommitExecutorError('staged_path_set_mismatch')
        if hashes!=dict(a['exact_staged_hashes']): raise TestEvidenceBoundLocalCommitExecutorError('staged_blob_hash_mismatch')
        if self._git(repo,'diff','--name-only').strip(): raise TestEvidenceBoundLocalCommitExecutorError('unstaged_tracked_drift_rejected')
        if self._git(repo,'ls-files','--others','--exclude-standard').strip(): raise TestEvidenceBoundLocalCommitExecutorError('unexpected_untracked_files_rejected')
        before=self._git(repo,'rev-parse','HEAD').strip(); self._git(repo,'commit','-m',str(commit_message)); after=self._git(repo,'rev-parse','HEAD').strip()
        if self._git(repo,'rev-parse',f'{after}^').strip()!=before: raise TestEvidenceBoundLocalCommitExecutorError('commit_parent_mismatch')
        r={'schema_version':1,'component_version':str(component_version),'record_kind':'zoeos_test_evidence_bound_local_commit_receipt','source_commit_preparation_fingerprint':a['commit_preparation_fingerprint'],'source_required_test_evidence_fingerprint':d['required_test_evidence_fingerprint'],'candidate_id':str(a['candidate_id']),'previous_head':before,'commit_sha':after,'committed_file_count':len(paths),'committed_paths':paths,'committed_hashes':hashes,'required_tests':sorted(a['required_tests']),'test_evidence_bound_to_commit':True,'commit_parent_verified':True,'commit_created':True,'push_performed':False,'force_push_used':False}
        r['test_evidence_bound_commit_fingerprint']=_h(_c(r)); return r
    @staticmethod
    def verify_receipt(r):
        r=dict(r or {}); fp=str(r.get('test_evidence_bound_commit_fingerprint') or ''); m=dict(r); m.pop('test_evidence_bound_commit_fingerprint',None); reasons=[]
        if len(fp)!=64 or _h(_c(m))!=fp: reasons.append('test_evidence_bound_commit_fingerprint_mismatch')
        if r.get('test_evidence_bound_to_commit') is not True: reasons.append('test_evidence_bound_to_commit_required')
        if r.get('commit_created') is not True: reasons.append('commit_created_required')
        if r.get('push_performed') is not False: reasons.append('push_performed_must_be_false')
        if r.get('force_push_used') is not False: reasons.append('force_push_used_must_be_false')
        return Verification(not reasons,tuple(reasons))
