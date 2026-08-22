from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,subprocess
class InheritedLineageStagingBoundCommitExecutorError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class InheritedLineageStagingBoundCommitExecutor:
    ALLOWED_SOURCES={"verified_candidate","verified_merge_commit"}
    @staticmethod
    def _source_rank(source): return 1 if source=="verified_merge_commit" else 0
    @staticmethod
    def _run(repo,*args,binary=False):
        p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=not binary,check=False)
        if p.returncode!=0:
            err=p.stderr.decode(errors="replace") if binary else p.stderr
            raise InheritedLineageStagingBoundCommitExecutorError("git_command_failed:"+" ".join(args)+":"+err.strip())
        return p.stdout
    @classmethod
    def _verify_staging_receipt(cls,r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("staging_execution_fingerprint") or "")
        m=dict(r); m.pop("staging_execution_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("staging_receipt_schema_version")
        if len(fp)!=64: reasons.append("staging_execution_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("staging_execution_fingerprint_mismatch")
        source=str(r.get("selected_source_kind") or ""); rank=int(r.get("selected_source_rank") or 0)
        if source not in cls.ALLOWED_SOURCES: reasons.append("selected_source_kind_invalid")
        elif rank!=cls._source_rank(source): reasons.append("selected_source_rank_mismatch")
        inherited=r.get("selected_has_inherited_lineage")
        if inherited is True:
            isrc=str(r.get("selected_inherited_source_kind") or ""); irank=int(r.get("selected_inherited_source_rank") or 0)
            if isrc not in cls.ALLOWED_SOURCES: reasons.append("selected_inherited_source_kind_invalid")
            elif irank!=cls._source_rank(isrc): reasons.append("selected_inherited_source_rank_mismatch")
            if r.get("selected_inherited_source_identity_preserved") is not True: reasons.append("selected_inherited_identity_preservation_required")
            if r.get("inherited_source_identity_preserved_through_staging") is not True: reasons.append("inherited_staging_identity_preservation_required")
        elif inherited is False:
            if any(r.get(k) is not None for k in ("selected_inherited_source_kind","selected_inherited_source_rank","selected_inherited_source_identity_preserved","inherited_source_identity_preserved_through_staging")): reasons.append("non_inherited_receipt_must_not_claim_inherited_fields")
        else: reasons.append("selected_has_inherited_lineage_required")
        paths=list(r.get("staged_paths") or []); hashes=dict(r.get("staged_hashes") or {})
        if int(r.get("staged_count") or 0)!=len(paths): reasons.append("staged_count_mismatch")
        if set(paths)!=set(hashes): reasons.append("staged_hash_map_mismatch")
        for k in ("current_source_identity_preserved_through_staging","inherited_lineage_remained_integrity_only","index_was_clean_before_staging","working_tree_hashes_verified_before_staging","exact_path_set_staged","staged_blob_hashes_verified","staging_performed"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("commit_created","push_performed","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    @staticmethod
    def _index_snapshot(repo):
        out=InheritedLineageStagingBoundCommitExecutor._run(repo,"diff","--cached","--name-only","--diff-filter=A")
        paths=[x.strip() for x in out.splitlines() if x.strip()]; hashes={}
        for path in paths:
            blob=InheritedLineageStagingBoundCommitExecutor._run(repo,"show",f":{path}",binary=True); hashes[path]=_h(blob)
        return sorted(paths),hashes
    def execute(self,receipt,repository,*,commit_message,component_version):
        r=dict(receipt or {}); reasons=list(self._verify_staging_receipt(r)); repo=Path(repository).expanduser().resolve(); msg=str(commit_message or "").strip()
        if not repo.is_dir(): reasons.append("repository_directory_required")
        if not (repo/'.git').exists(): reasons.append("git_repository_required")
        if not msg: reasons.append("commit_message_required")
        if len(msg)>120: reasons.append("commit_message_too_long")
        if not str(component_version or '').strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise InheritedLineageStagingBoundCommitExecutorError('|'.join(reasons))
        expected_paths=sorted(r['staged_paths']); expected_hashes=dict(r['staged_hashes'])
        observed_paths,observed_hashes=self._index_snapshot(repo)
        if observed_paths!=expected_paths: raise InheritedLineageStagingBoundCommitExecutorError('staged_path_set_mismatch')
        if observed_hashes!=expected_hashes: raise InheritedLineageStagingBoundCommitExecutorError('staged_blob_hash_mismatch')
        before=self._run(repo,'rev-parse','HEAD').strip()
        self._run(repo,'-c','user.name=ZoeOS Automation','-c','user.email=zoeos@local.invalid','commit','-m',msg,'--no-gpg-sign')
        after=self._run(repo,'rev-parse','HEAD').strip()
        if after==before: raise InheritedLineageStagingBoundCommitExecutorError('commit_head_did_not_advance')
        committed=[x.strip() for x in self._run(repo,'diff-tree','--no-commit-id','--name-only','-r',after).splitlines() if x.strip()]
        if sorted(committed)!=expected_paths: raise InheritedLineageStagingBoundCommitExecutorError('committed_path_set_mismatch')
        if self._run(repo,'diff','--cached','--name-only').strip(): raise InheritedLineageStagingBoundCommitExecutorError('index_not_clean_after_commit')
        inherited=bool(r['selected_has_inherited_lineage'])
        out={"schema_version":1,"component_version":str(component_version),"record_kind":"inherited_lineage_staging_bound_commit_execution_receipt","staging_execution_fingerprint":r['staging_execution_fingerprint'],"commit_preparation_fingerprint":r['commit_preparation_fingerprint'],"branch_name":r['branch_name'],"selected_parent_sha":r['selected_parent_sha'],"selected_source_kind":r['selected_source_kind'],"selected_source_rank":int(r['selected_source_rank']),"selected_has_inherited_lineage":inherited,"selected_inherited_source_kind":r.get('selected_inherited_source_kind'),"selected_inherited_source_rank":r.get('selected_inherited_source_rank'),"selected_inherited_source_identity_preserved":r.get('selected_inherited_source_identity_preserved'),"current_source_identity_preserved_through_commit":True,"inherited_source_identity_preserved_through_commit":True if inherited else None,"inherited_lineage_remained_integrity_only":True,"parent_commit_sha":before,"commit_sha":after,"commit_message":msg,"committed_paths":expected_paths,"committed_hashes":expected_hashes,"exact_staged_set_reverified_before_commit":True,"exact_staged_hashes_reverified_before_commit":True,"exact_committed_path_set_verified":True,"index_clean_after_commit":True,"commit_created":True,"push_performed":False,"merge_performed":False,"promotion_performed":False,"remote_mutation_performed":False}
        out['commit_execution_fingerprint']=_h(_c(out)); return out
    @classmethod
    def verify_receipt(cls,r):
        r=dict(r or {}); reasons=[]; fp=str(r.get('commit_execution_fingerprint') or '')
        m=dict(r); m.pop('commit_execution_fingerprint',None)
        if r.get('schema_version')!=1: reasons.append('schema_version')
        if len(fp)!=64: reasons.append('commit_execution_fingerprint_missing')
        elif _h(_c(m))!=fp: reasons.append('commit_execution_fingerprint_mismatch')
        source=str(r.get('selected_source_kind') or ''); rank=int(r.get('selected_source_rank') or 0)
        if source not in cls.ALLOWED_SOURCES: reasons.append('selected_source_kind_invalid')
        elif rank!=cls._source_rank(source): reasons.append('selected_source_rank_mismatch')
        inherited=r.get('selected_has_inherited_lineage')
        if inherited is True:
            isrc=str(r.get('selected_inherited_source_kind') or ''); irank=int(r.get('selected_inherited_source_rank') or 0)
            if isrc not in cls.ALLOWED_SOURCES: reasons.append('selected_inherited_source_kind_invalid')
            elif irank!=cls._source_rank(isrc): reasons.append('selected_inherited_source_rank_mismatch')
            if r.get('selected_inherited_source_identity_preserved') is not True: reasons.append('selected_inherited_identity_preservation_required')
            if r.get('inherited_source_identity_preserved_through_commit') is not True: reasons.append('inherited_commit_identity_preservation_required')
        elif inherited is False:
            if any(r.get(k) is not None for k in ('selected_inherited_source_kind','selected_inherited_source_rank','selected_inherited_source_identity_preserved','inherited_source_identity_preserved_through_commit')): reasons.append('non_inherited_receipt_must_not_claim_inherited_fields')
        else: reasons.append('selected_has_inherited_lineage_required')
        if len(str(r.get('parent_commit_sha') or ''))!=40: reasons.append('parent_commit_sha_required')
        if len(str(r.get('commit_sha') or ''))!=40: reasons.append('commit_sha_required')
        if r.get('parent_commit_sha')==r.get('commit_sha'): reasons.append('commit_must_advance_head')
        for k in ('current_source_identity_preserved_through_commit','inherited_lineage_remained_integrity_only','exact_staged_set_reverified_before_commit','exact_staged_hashes_reverified_before_commit','exact_committed_path_set_verified','index_clean_after_commit','commit_created'):
            if r.get(k) is not True: reasons.append(k+'_required')
        for k in ('push_performed','merge_performed','promotion_performed','remote_mutation_performed'):
            if r.get(k) is not False: reasons.append(k+'_must_be_false')
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
