from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,os,tempfile

class AtomicConsumptionLedgerPersistenceError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
def _h(v):
    return hashlib.sha256(v).hexdigest()

class AtomicConsumptionLedgerPersistence:
    FILE_NAME="single_append_consumption_ledger.json"

    @staticmethod
    def verify_snapshot(snapshot):
        s=dict(snapshot or {})
        reasons=[]
        fp=str(s.get("consumption_ledger_fingerprint") or "")
        m=dict(s); m.pop("consumption_ledger_fingerprint",None)
        if s.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("consumption_ledger_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("consumption_ledger_fingerprint_mismatch")
        entries=list(s.get("entries") or [])
        seen=set()
        for entry in entries:
            auth=str(entry.get("history_append_authorization_fingerprint") or "")
            if len(auth)!=64: reasons.append("authorization_fingerprint_required")
            if auth in seen: reasons.append("duplicate_consumed_authorization")
            seen.add(auth)
            if entry.get("consumed") is not True: reasons.append("consumed_flag_required")
            if entry.get("reusable") is not False: reasons.append("reusable_must_be_false")
        if int(s.get("consumed_count") or 0)!=len(entries): reasons.append("consumed_count_mismatch")
        if s.get("all_entries_non_reusable") is not True: reasons.append("all_entries_non_reusable_required")
        for k in ("file_mutation_performed","repository_action_performed","promotion_performed"):
            if s.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))

    @staticmethod
    def _safe_root(path):
        root=Path(path).expanduser().resolve()
        if root.name in {"zoeos_integration","tests",".git"}:
            raise AtomicConsumptionLedgerPersistenceError("ledger_root_must_be_dedicated")
        return root

    def persist(self,snapshot,ledger_root,*,component_version):
        reasons=list(self.verify_snapshot(snapshot).reasons)
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        root=self._safe_root(ledger_root)
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise AtomicConsumptionLedgerPersistenceError("|".join(reasons))
        root.mkdir(parents=True,exist_ok=True)
        target=root/self.FILE_NAME
        payload={
            "schema_version":1,
            "component_version":str(component_version),
            "artifact_kind":"single_append_consumption_ledger",
            "snapshot":snapshot,
            "source_ledger_fingerprint":snapshot["consumption_ledger_fingerprint"],
            "atomic_replace_required":True,
            "checksum_verification_required":True,
            "repository_action_allowed":False,
            "promotion_allowed":False,
        }
        raw=(json.dumps(payload,sort_keys=True,indent=2,ensure_ascii=False)+"\n").encode("utf-8")
        expected=_h(raw)
        fd,tmp=tempfile.mkstemp(prefix=".single_append_consumption_ledger.",suffix=".tmp",dir=str(root))
        try:
            with os.fdopen(fd,"wb") as f:
                f.write(raw); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,target)
            persisted=target.read_bytes()
            actual=_h(persisted)
            if actual!=expected:
                raise AtomicConsumptionLedgerPersistenceError("post_write_checksum_mismatch")
            parsed=json.loads(persisted.decode("utf-8"))
            if parsed.get("source_ledger_fingerprint")!=snapshot["consumption_ledger_fingerprint"]:
                raise AtomicConsumptionLedgerPersistenceError("persisted_ledger_fingerprint_mismatch")
            if not self.verify_snapshot(parsed.get("snapshot")).ok:
                raise AtomicConsumptionLedgerPersistenceError("persisted_snapshot_invalid")
            receipt={
                "schema_version":1,
                "component_version":str(component_version),
                "operation_kind":"atomic_consumption_ledger_persistence",
                "ledger_artifact_name":self.FILE_NAME,
                "ledger_artifact_path":str(target),
                "source_ledger_fingerprint":snapshot["consumption_ledger_fingerprint"],
                "persisted_sha256":actual,
                "consumed_count":int(snapshot.get("consumed_count") or 0),
                "atomic_replace_performed":True,
                "post_write_checksum_verified":True,
                "json_parse_verified":True,
                "snapshot_reverified_after_write":True,
                "file_mutation_scope":"dedicated_consumption_ledger_only",
                "repository_action_performed":False,
                "git_command_executed":False,
                "staging_performed":False,
                "push_performed":False,
                "merge_performed":False,
                "promotion_performed":False,
            }
            receipt["ledger_persistence_receipt_fingerprint"]=_h(_c(receipt))
            return receipt
        finally:
            if os.path.exists(tmp): os.unlink(tmp)

    @staticmethod
    def verify_receipt(receipt):
        r=dict(receipt or {})
        reasons=[]
        fp=str(r.get("ledger_persistence_receipt_fingerprint") or "")
        m=dict(r); m.pop("ledger_persistence_receipt_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("ledger_persistence_receipt_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("ledger_persistence_receipt_fingerprint_mismatch")
        for k in ("source_ledger_fingerprint","persisted_sha256"):
            if len(str(r.get(k) or ""))!=64: reasons.append(k+"_required")
        for k in ("atomic_replace_performed","post_write_checksum_verified","json_parse_verified","snapshot_reverified_after_write"):
            if r.get(k) is not True: reasons.append(k+"_required")
        if r.get("file_mutation_scope")!="dedicated_consumption_ledger_only":
            reasons.append("file_mutation_scope_mismatch")
        for k in ("repository_action_performed","git_command_executed","staging_performed","push_performed","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
