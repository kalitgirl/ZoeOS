from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
from .extension_bound_history_append import ExtensionBoundHistoryAppend
from .bounded_state_history_writer import BoundedStateHistoryWriter

class AuthorizationBoundHistoryWriterError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()

class AuthorizationBoundHistoryWriter:
    """Revalidate one exact append authorization immediately before the bounded writer executes."""
    def __init__(self,*,max_generations=16):
        self.writer=BoundedStateHistoryWriter(max_generations=max_generations)

    def write(self,state,history_root,authorization,*,component_version):
        a=dict(authorization or {}); reasons=list(ExtensionBoundHistoryAppend.verify(a).reasons)
        state_fp=str((state or {}).get('state_fingerprint') or '')
        generation=int(a.get('requested_generation') or 0)
        if a.get('append_allowed') is not True: reasons.append('append_authorization_required')
        if a.get('requires_writer_revalidation') is not True: reasons.append('writer_revalidation_required')
        if str(a.get('state_fingerprint') or '')!=state_fp: reasons.append('authorized_state_fingerprint_mismatch')
        if generation<=0: reasons.append('authorized_generation_required')
        if not str(component_version or '').strip(): reasons.append('component_version_required')
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise AuthorizationBoundHistoryWriterError('|'.join(reasons))
        receipt=self.writer.write(state,history_root,generation=generation,component_version=component_version)
        if receipt.get('generation')!=generation: raise AuthorizationBoundHistoryWriterError('writer_generation_receipt_mismatch')
        if receipt.get('state_fingerprint')!=state_fp: raise AuthorizationBoundHistoryWriterError('writer_state_fingerprint_receipt_mismatch')
        out={
          'schema_version':1,'component_version':str(component_version),
          'operation_kind':'authorization_bound_history_write',
          'history_append_authorization_fingerprint':a['history_append_authorization_fingerprint'],
          'history_extension_fingerprint':a['history_extension_fingerprint'],
          'generation':generation,'state_fingerprint':state_fp,
          'writer_receipt_fingerprint':receipt['history_write_receipt_fingerprint'],
          'writer_revalidation_performed':True,'authorization_generation_matched':True,
          'authorization_state_fingerprint_matched':True,'bounded_writer_completed':True,
          'file_mutation_scope':'dedicated_state_history_only','repository_action_performed':False,
          'git_command_executed':False,'staging_performed':False,'push_performed':False,
          'merge_performed':False,'promotion_performed':False,
        }
        out['authorization_bound_write_fingerprint']=_h(_c(out)); return out

    @staticmethod
    def verify(receipt):
        r=dict(receipt or {}); reasons=[]; fp=str(r.get('authorization_bound_write_fingerprint') or '')
        m=dict(r); m.pop('authorization_bound_write_fingerprint',None)
        if r.get('schema_version')!=1: reasons.append('schema_version')
        if len(fp)!=64: reasons.append('authorization_bound_write_fingerprint_missing')
        elif _h(_c(m))!=fp: reasons.append('authorization_bound_write_fingerprint_mismatch')
        for k in ('history_append_authorization_fingerprint','history_extension_fingerprint','state_fingerprint','writer_receipt_fingerprint'):
            if len(str(r.get(k) or ''))!=64: reasons.append(k+'_required')
        for k in ('writer_revalidation_performed','authorization_generation_matched','authorization_state_fingerprint_matched','bounded_writer_completed'):
            if r.get(k) is not True: reasons.append(k+'_required')
        if r.get('file_mutation_scope')!='dedicated_state_history_only': reasons.append('file_mutation_scope_mismatch')
        for k in ('repository_action_performed','git_command_executed','staging_performed','push_performed','merge_performed','promotion_performed'):
            if r.get(k) is not False: reasons.append(k+'_must_be_false')
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
