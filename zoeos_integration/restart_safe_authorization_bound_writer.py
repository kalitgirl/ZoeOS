from __future__ import annotations

from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,os,tempfile

class RestartSafeAuthorizationBoundWriterError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
def _h(v):
    return hashlib.sha256(v).hexdigest()

class RestartSafeAuthorizationBoundWriter:
    """
    Actual bounded state-history write boundary for restart-safe append
    authorization.

    The writer accepts only the v1.21.5.5.19 restart-safe authorization,
    revalidates its seal immediately before writing, requires exact generation
    and state-fingerprint matches, writes only one dedicated generation file,
    and verifies the bytes after atomic replacement.

    No Git, staging, push, merge, release, or promotion operation is performed.
    """

    STATE_FILE='zoeos_runtime_state.json'

    @staticmethod
    def verify_state(state):
        s=dict(state or {}); reasons=[]
        fp=str(s.get('state_fingerprint') or '')
        m=dict(s); m.pop('state_fingerprint',None)
        if s.get('schema_version')!=1: reasons.append('state_schema_version')
        if len(fp)!=64: reasons.append('state_fingerprint_missing')
        elif _h(_c(m))!=fp: reasons.append('state_fingerprint_mismatch')
        for k in ('stable_lineage','failed_learning','held_candidates'):
            if not isinstance(s.get(k),list): reasons.append(k+'_must_be_list')
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))

    @staticmethod
    def verify_authorization(a):
        a=dict(a or {}); reasons=[]
        fp=str(a.get('restart_safe_append_authorization_fingerprint') or '')
        m=dict(a); m.pop('restart_safe_append_authorization_fingerprint',None)
        if a.get('schema_version')!=1: reasons.append('authorization_schema_version')
        if a.get('authorization_kind')!='restart_safe_extension_bound_history_append':
            reasons.append('authorization_kind_mismatch')
        if len(fp)!=64: reasons.append('restart_safe_append_authorization_fingerprint_missing')
        elif _h(_c(m))!=fp: reasons.append('restart_safe_append_authorization_fingerprint_mismatch')
        for k in ('persisted_replay_protection_verified','authorization_is_unconsumed','single_append_scope','writer_revalidation_required'):
            if a.get(k) is not True: reasons.append(k+'_required')
        for k in ('history_extension_fingerprint','authorization_gate_fingerprint','consumption_ledger_fingerprint','ledger_artifact_sha256','state_fingerprint','authorization_identity_fingerprint'):
            if len(str(a.get(k) or ''))!=64: reasons.append(k+'_required')
        if int(a.get('requested_generation') or 0)<=int(a.get('current_latest_generation') or 0):
            reasons.append('requested_generation_must_increase')
        for k in ('file_mutation_performed','repository_action_performed','promotion_performed'):
            if a.get(k) is not False: reasons.append(k+'_must_be_false')
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))

    @staticmethod
    def _safe_root(path):
        root=Path(path).expanduser().resolve()
        if root.name in {'zoeos_integration','tests','.git'}:
            raise RestartSafeAuthorizationBoundWriterError('history_root_must_be_dedicated')
        return root

    def write(self,state,authorization,history_root,*,generation,component_version):
        s=dict(state or {}); a=dict(authorization or {})
        reasons=list(self.verify_state(s).reasons)+list(self.verify_authorization(a).reasons)
        generation=int(generation or 0)
        if generation!=int(a.get('requested_generation') or 0): reasons.append('authorization_generation_mismatch')
        if str(s.get('state_fingerprint') or '')!=str(a.get('state_fingerprint') or ''):
            reasons.append('authorization_state_fingerprint_mismatch')
        if not str(component_version or '').strip(): reasons.append('component_version_required')
        root=self._safe_root(history_root)
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise RestartSafeAuthorizationBoundWriterError('|'.join(reasons))

        root.mkdir(parents=True,exist_ok=True)
        generation_dir=root/f'{generation:08d}'
        if generation_dir.exists():
            raise RestartSafeAuthorizationBoundWriterError('generation_already_exists')
        generation_dir.mkdir()
        target=generation_dir/self.STATE_FILE

        artifact={
            'schema_version':1,
            'component_version':str(component_version),
            'artifact_kind':'zoeos_runtime_state',
            'generation':generation,
            'state':s,
            'source_state_fingerprint':s['state_fingerprint'],
            'restart_safe_append_authorization_fingerprint':a['restart_safe_append_authorization_fingerprint'],
            'authorization_gate_fingerprint':a['authorization_gate_fingerprint'],
            'consumption_ledger_fingerprint':a['consumption_ledger_fingerprint'],
            'atomic_replace_required':True,
            'checksum_verification_required':True,
            'repository_action_allowed':False,
            'promotion_allowed':False,
        }
        raw=(json.dumps(artifact,sort_keys=True,indent=2,ensure_ascii=False)+'\n').encode('utf-8')
        expected=_h(raw)
        fd,tmp=tempfile.mkstemp(prefix='.zoeos_runtime_state.',suffix='.tmp',dir=str(generation_dir))
        try:
            with os.fdopen(fd,'wb') as handle:
                handle.write(raw); handle.flush(); os.fsync(handle.fileno())
            os.replace(tmp,target)
            persisted=target.read_bytes(); actual=_h(persisted)
            if actual!=expected: raise RestartSafeAuthorizationBoundWriterError('post_write_checksum_mismatch')
            parsed=json.loads(persisted.decode('utf-8'))
            if parsed.get('restart_safe_append_authorization_fingerprint')!=a['restart_safe_append_authorization_fingerprint']:
                raise RestartSafeAuthorizationBoundWriterError('persisted_authorization_fingerprint_mismatch')
            if parsed.get('source_state_fingerprint')!=s['state_fingerprint']:
                raise RestartSafeAuthorizationBoundWriterError('persisted_state_fingerprint_mismatch')

            receipt={
                'schema_version':1,
                'component_version':str(component_version),
                'operation_kind':'restart_safe_authorization_bound_history_write',
                'restart_safe_append_authorization_fingerprint':a['restart_safe_append_authorization_fingerprint'],
                'authorization_gate_fingerprint':a['authorization_gate_fingerprint'],
                'consumption_ledger_fingerprint':a['consumption_ledger_fingerprint'],
                'generation':generation,
                'state_fingerprint':s['state_fingerprint'],
                'state_path':str(target),
                'state_sha256':actual,
                'writer_revalidation_performed':True,
                'authorization_generation_matched':True,
                'authorization_state_fingerprint_matched':True,
                'persisted_replay_protection_verified':True,
                'atomic_write_verified':True,
                'post_write_checksum_verified':True,
                'file_mutation_scope':'dedicated_state_history_generation_only',
                'repository_action_performed':False,
                'git_command_executed':False,
                'staging_performed':False,
                'push_performed':False,
                'merge_performed':False,
                'promotion_performed':False,
            }
            receipt['restart_safe_writer_receipt_fingerprint']=_h(_c(receipt))
            return receipt
        finally:
            if os.path.exists(tmp): os.unlink(tmp)

    @staticmethod
    def verify_receipt(r):
        r=dict(r or {}); reasons=[]
        fp=str(r.get('restart_safe_writer_receipt_fingerprint') or '')
        m=dict(r); m.pop('restart_safe_writer_receipt_fingerprint',None)
        if r.get('schema_version')!=1: reasons.append('schema_version')
        if len(fp)!=64: reasons.append('restart_safe_writer_receipt_fingerprint_missing')
        elif _h(_c(m))!=fp: reasons.append('restart_safe_writer_receipt_fingerprint_mismatch')
        for k in ('restart_safe_append_authorization_fingerprint','authorization_gate_fingerprint','consumption_ledger_fingerprint','state_fingerprint','state_sha256'):
            if len(str(r.get(k) or ''))!=64: reasons.append(k+'_required')
        for k in ('writer_revalidation_performed','authorization_generation_matched','authorization_state_fingerprint_matched','persisted_replay_protection_verified','atomic_write_verified','post_write_checksum_verified'):
            if r.get(k) is not True: reasons.append(k+'_required')
        if r.get('file_mutation_scope')!='dedicated_state_history_generation_only': reasons.append('file_mutation_scope_mismatch')
        for k in ('repository_action_performed','git_command_executed','staging_performed','push_performed','merge_performed','promotion_performed'):
            if r.get(k) is not False: reasons.append(k+'_must_be_false')
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
