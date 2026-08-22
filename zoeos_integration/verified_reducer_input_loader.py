from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json
class VerifiedReducerInputLoaderError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class VerifiedReducerInputLoader:
    GENESIS="0"*64
    @staticmethod
    def _verify_entry(e):
        e=dict(e or {}); reasons=[]; fp=str(e.get("evolution_journal_fingerprint") or ""); m=dict(e); m.pop("evolution_journal_fingerprint",None)
        if e.get("schema_version")!=1: reasons.append("journal_schema_version")
        if len(fp)!=64: reasons.append("evolution_journal_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("evolution_journal_fingerprint_mismatch")
        prov=dict(e.get("validation_provenance") or {}); pfp=str(prov.get("validation_provenance_fingerprint") or ""); pm=dict(prov); pm.pop("validation_provenance_fingerprint",None)
        if len(pfp)!=64: reasons.append("validation_provenance_fingerprint_missing")
        elif _h(_c(pm))!=pfp: reasons.append("validation_provenance_fingerprint_mismatch")
        if e.get("outcome") not in {"success","failure"}: reasons.append("outcome_invalid")
        for k in ("learning_signal_ready","safe_for_future_proposal_ranking","journal_only"):
            if e.get(k) is not True: reasons.append(k+"_required")
        for k in ("network_action_performed","repository_action_performed","code_modified","project_command_executed","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if e.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    @classmethod
    def verify_store(cls,path):
        p=Path(path)
        if not p.exists(): return Verification(False,("store_missing",))
        reasons=[]; prev=cls.GENESIS; seen=set(); seq=1
        lines=p.read_text().splitlines()
        if not lines: return Verification(False,("store_empty",))
        for n,raw in enumerate(lines,1):
            if not raw.strip(): reasons.append(f"line_{n}:blank_line"); continue
            try: r=json.loads(raw)
            except json.JSONDecodeError: reasons.append(f"line_{n}:invalid_json"); continue
            if r.get("sequence")!=seq: reasons.append(f"line_{n}:sequence_mismatch")
            if r.get("previous_record_hash")!=prev: reasons.append(f"line_{n}:previous_record_hash_mismatch")
            e=dict(r.get("entry") or {}); reasons.extend(f"line_{n}:{x}" for x in cls._verify_entry(e))
            efp=str(e.get("evolution_journal_fingerprint") or "")
            if efp in seen: reasons.append(f"line_{n}:duplicate_journal_entry")
            seen.add(efp); prov=dict(e.get("validation_provenance") or {})
            if r.get("exact_head_sha")!=prov.get("exact_head_sha"): reasons.append(f"line_{n}:exact_head_sha_mismatch")
            if r.get("validation_run_id")!=prov.get("validation_run_id"): reasons.append(f"line_{n}:validation_run_id_mismatch")
            if r.get("validation_run_number")!=prov.get("validation_run_number"): reasons.append(f"line_{n}:validation_run_number_mismatch")
            rh=str(r.get("record_hash") or ""); mm=dict(r); mm.pop("record_hash",None)
            if len(rh)!=64: reasons.append(f"line_{n}:record_hash_missing")
            elif _h(_c(mm))!=rh: reasons.append(f"line_{n}:record_hash_mismatch")
            if not any(x.startswith(f"line_{n}:") for x in reasons): prev=rh
            seq+=1
        return Verification(not reasons,tuple(reasons))
    @classmethod
    def load(cls,path,*,component_version):
        if not str(component_version or "").strip(): raise VerifiedReducerInputLoaderError("component_version_required")
        check=cls.verify_store(path)
        if not check.ok: raise VerifiedReducerInputLoaderError("|".join(check.reasons))
        records=[json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]; entries=[dict(r["entry"]) for r in records]
        out={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_verified_evolution_reducer_input","entry_count":len(entries),"entries":entries,"journal_fingerprints":[e["evolution_journal_fingerprint"] for e in entries],"chain_tip_record_hash":records[-1]["record_hash"],"source_store_verified":True,"entry_order_preserved":True,"canonical_entries_unchanged":True,"reducer_ready":True,"read_only":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"code_modified":False}
        out["reducer_input_fingerprint"]=_h(_c(out)); return out
    @staticmethod
    def verify_reducer_input(v):
        v=dict(v or {}); reasons=[]; fp=str(v.get("reducer_input_fingerprint") or ""); m=dict(v); m.pop("reducer_input_fingerprint",None)
        if v.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("reducer_input_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("reducer_input_fingerprint_mismatch")
        if int(v.get("entry_count") or 0)!=len(v.get("entries") or []): reasons.append("entry_count_mismatch")
        if len(v.get("entries") or [])!=len(v.get("journal_fingerprints") or []): reasons.append("journal_fingerprint_count_mismatch")
        for k in ("source_store_verified","entry_order_preserved","canonical_entries_unchanged","reducer_ready","read_only"):
            if v.get(k) is not True: reasons.append(k+"_required")
        for k in ("network_action_performed","repository_action_performed","project_command_executed","code_modified"):
            if v.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
