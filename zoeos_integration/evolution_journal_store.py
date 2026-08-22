from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,os,tempfile
class EvolutionJournalStoreError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class EvolutionJournalStore:
    GENESIS="0"*64
    @staticmethod
    def _verify_entry(e):
        e=dict(e or {}); reasons=[]; fp=str(e.get('evolution_journal_fingerprint') or ''); m=dict(e); m.pop('evolution_journal_fingerprint',None)
        if e.get('schema_version')!=1: reasons.append('journal_schema_version')
        if len(fp)!=64: reasons.append('journal_fingerprint_missing')
        elif _h(_c(m))!=fp: reasons.append('journal_fingerprint_mismatch')
        if e.get('outcome') not in {'success','failure','rollback'}: reasons.append('journal_outcome_invalid')
        for k in ('tests_run','lesson','next_safe_step'):
            if not e.get(k): reasons.append('journal_'+k+'_required')
        for k in ('learning_signal_ready','safe_for_future_proposal_ranking','journal_only'):
            if e.get(k) is not True: reasons.append(k+'_required')
        for k in ('repository_action_performed','code_modified','project_command_executed','staging_performed','commit_created','push_performed','merge_performed','promotion_performed'):
            if e.get(k) is not False: reasons.append(k+'_must_be_false')
        return tuple(dict.fromkeys(reasons))
    @classmethod
    def _verify_record(cls,r,seq,prev):
        r=dict(r or {}); reasons=[]
        if int(r.get('sequence') or 0)!=seq: reasons.append('sequence_mismatch')
        if str(r.get('previous_record_hash') or '')!=prev: reasons.append('previous_record_hash_mismatch')
        reasons.extend(cls._verify_entry(r.get('entry') or {})); fp=str(r.get('record_hash') or ''); m=dict(r); m.pop('record_hash',None)
        if len(fp)!=64: reasons.append('record_hash_missing')
        elif _h(_c(m))!=fp: reasons.append('record_hash_mismatch')
        return tuple(dict.fromkeys(reasons))
    @classmethod
    def verify_store(cls,path):
        p=Path(path)
        if not p.exists(): return Verification(True,())
        reasons=[]; prev=cls.GENESIS; seen=set(); seq=1
        for n,raw in enumerate(p.read_text().splitlines(),1):
            if not raw.strip(): reasons.append(f'blank_line_{n}'); continue
            try: rec=json.loads(raw)
            except json.JSONDecodeError: reasons.append(f'invalid_json_line_{n}'); continue
            rr=cls._verify_record(rec,seq,prev); reasons.extend(f'line_{n}:{x}' for x in rr)
            efp=str(dict(rec.get('entry') or {}).get('evolution_journal_fingerprint') or '')
            if efp in seen: reasons.append(f'line_{n}:duplicate_journal_entry')
            seen.add(efp)
            if not rr: prev=str(rec['record_hash'])
            seq+=1
        return Verification(not reasons,tuple(reasons))
    @classmethod
    def load_verified_entries(cls,path):
        v=cls.verify_store(path)
        if not v.ok: raise EvolutionJournalStoreError('|'.join(v.reasons))
        p=Path(path)
        if not p.exists(): return []
        return [json.loads(x)['entry'] for x in p.read_text().splitlines() if x.strip()]
    @classmethod
    def append(cls,path,entry):
        p=Path(path).expanduser().resolve(); p.parent.mkdir(parents=True,exist_ok=True); reasons=list(cls._verify_entry(entry)); existing=cls.load_verified_entries(p); fp=str(dict(entry or {}).get('evolution_journal_fingerprint') or '')
        if any(str(x.get('evolution_journal_fingerprint') or '')==fp for x in existing): reasons.append('duplicate_journal_entry')
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise EvolutionJournalStoreError('|'.join(reasons))
        prev=cls.GENESIS; seq=1
        if p.exists() and p.stat().st_size:
            tail=json.loads(p.read_text().splitlines()[-1]); prev=str(tail['record_hash']); seq=int(tail['sequence'])+1
        rec={'schema_version':1,'record_kind':'zoeos_evolution_journal_store_record','sequence':seq,'previous_record_hash':prev,'entry':dict(entry)}; rec['record_hash']=_h(_c(rec))
        old=p.read_bytes() if p.exists() else b''; new=old+(json.dumps(rec,sort_keys=True,separators=(",",":"),ensure_ascii=False)+'\n').encode()
        fd,tmp=tempfile.mkstemp(prefix='.zoeos-evolution-journal-',dir=str(p.parent)); tp=Path(tmp)
        try:
            with os.fdopen(fd,'wb') as h: h.write(new); h.flush(); os.fsync(h.fileno())
            os.replace(tp,p)
        finally:
            if tp.exists(): tp.unlink()
        v=cls.verify_store(p)
        if not v.ok: raise EvolutionJournalStoreError('post_append_verification_failed:'+'|'.join(v.reasons))
        return rec
