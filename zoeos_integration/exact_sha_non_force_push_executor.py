from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib, json, subprocess
class ExactShaNonForcePushExecutorError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class ExactShaNonForcePushExecutor:
    @staticmethod
    def _run(repo,*args):
        p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True,check=False)
        if p.returncode!=0: raise ExactShaNonForcePushExecutorError("git_command_failed:"+" ".join(args)+":"+p.stderr.strip())
        return p.stdout
    @staticmethod
    def verify_preparation(p):
        p=dict(p or {}); r=[]; fp=str(p.get("push_preparation_fingerprint") or ""); m=dict(p); m.pop("push_preparation_fingerprint",None)
        if p.get("schema_version")!=1:r.append("push_preparation_schema_version")
        if len(fp)!=64:r.append("push_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("push_preparation_fingerprint_mismatch")
        if p.get("validation_candidate_sha")!=p.get("commit_sha"):r.append("validation_candidate_sha_mismatch")
        if p.get("validation_status")!="completed":r.append("validation_status_must_be_completed")
        if p.get("validation_conclusion")!="success":r.append("validation_conclusion_must_be_success")
        if p.get("remote_name")!="origin":r.append("remote_name_must_be_origin")
        if p.get("target_branch")!=p.get("branch_name"):r.append("target_branch_must_match_commit_branch")
        for k in ("exact_commit_validation_verified","push_permitted_next","push_requires_exact_commit_sha","push_requires_no_force","preparation_only"):
            if p.get(k) is not True:r.append(k+"_required")
        for k in ("repository_action_performed","push_performed","merge_performed","promotion_performed"):
            if p.get(k) is not False:r.append(k+"_must_be_false")
        return Verification(not r,tuple(dict.fromkeys(r)))
    def execute(self,preparation,repository,*,component_version):
        prep=dict(preparation or {}); r=list(self.verify_preparation(prep).reasons); repo=Path(repository).expanduser().resolve()
        if not repo.is_dir():r.append("repository_directory_required")
        if not (repo/'.git').exists():r.append("git_repository_required")
        if not str(component_version or '').strip():r.append("component_version_required")
        if r: raise ExactShaNonForcePushExecutorError('|'.join(dict.fromkeys(r)))
        expected=str(prep['commit_sha']); branch=str(prep['target_branch']); remote=str(prep['remote_name'])
        if self._run(repo,'rev-parse','HEAD').strip()!=expected: raise ExactShaNonForcePushExecutorError('local_head_mismatch')
        if self._run(repo,'branch','--show-current').strip()!=branch: raise ExactShaNonForcePushExecutorError('local_branch_mismatch')
        self._run(repo,'fetch','--no-tags',remote,branch); remote_head=self._run(repo,'rev-parse','FETCH_HEAD').strip()
        a=subprocess.run(['git','merge-base','--is-ancestor',remote_head,expected],cwd=str(repo),capture_output=True,text=True,check=False)
        if a.returncode!=0: raise ExactShaNonForcePushExecutorError('remote_branch_advanced_or_diverged')
        self._run(repo,'push','--porcelain',remote,f'{expected}:refs/heads/{branch}')
        after=self._run(repo,'ls-remote','--heads',remote,f'refs/heads/{branch}').strip()
        if not after: raise ExactShaNonForcePushExecutorError('remote_branch_missing_after_push')
        pushed=after.split()[0]
        if pushed!=expected: raise ExactShaNonForcePushExecutorError('remote_head_mismatch_after_push')
        out={'schema_version':1,'component_version':str(component_version),'record_kind':'exact_sha_non_force_push_execution_receipt','push_preparation_fingerprint':prep['push_preparation_fingerprint'],'validated_commit_sha':expected,'remote_name':remote,'target_branch':branch,'remote_head_before_push':remote_head,'remote_head_after_push':pushed,'local_head_reverified':True,'local_branch_reverified':True,'remote_head_reverified_before_push':True,'non_force_ancestry_check_passed':True,'exact_validated_sha_pushed':True,'remote_head_verified_after_push':True,'push_performed':True,'force_push_performed':False,'merge_performed':False,'promotion_performed':False,'release_performed':False}
        out['push_execution_fingerprint']=_h(_c(out)); return out
    @staticmethod
    def verify_receipt(r):
        r=dict(r or {}); x=[]; fp=str(r.get('push_execution_fingerprint') or ''); m=dict(r); m.pop('push_execution_fingerprint',None)
        if r.get('schema_version')!=1:x.append('schema_version')
        if len(fp)!=64:x.append('push_execution_fingerprint_missing')
        elif _h(_c(m))!=fp:x.append('push_execution_fingerprint_mismatch')
        if r.get('remote_head_after_push')!=r.get('validated_commit_sha'):x.append('remote_head_must_equal_validated_commit')
        for k in ('local_head_reverified','local_branch_reverified','remote_head_reverified_before_push','non_force_ancestry_check_passed','exact_validated_sha_pushed','remote_head_verified_after_push','push_performed'):
            if r.get(k) is not True:x.append(k+'_required')
        for k in ('force_push_performed','merge_performed','promotion_performed','release_performed'):
            if r.get(k) is not False:x.append(k+'_must_be_false')
        return Verification(not x,tuple(dict.fromkeys(x)))
