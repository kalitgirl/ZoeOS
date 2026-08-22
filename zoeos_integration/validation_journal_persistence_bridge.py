from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib, json, os, tempfile

class ValidationJournalPersistenceBridgeError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
def _h(v): return hashlib.sha256(v).hexdigest()

class ValidationJournalPersistenceBridge:
    GENESIS = "0" * 64

    @staticmethod
    def _verify_entry(e):
        e = dict(e or {}); reasons = []
        fp = str(e.get("evolution_journal_fingerprint") or "")
        m = dict(e); m.pop("evolution_journal_fingerprint", None)
        if e.get("schema_version") != 1: reasons.append("journal_schema_version")
        if len(fp) != 64: reasons.append("evolution_journal_fingerprint_missing")
        elif _h(_c(m)) != fp: reasons.append("evolution_journal_fingerprint_mismatch")
        prov = dict(e.get("validation_provenance") or {})
        pfp = str(prov.get("validation_provenance_fingerprint") or "")
        pm = dict(prov); pm.pop("validation_provenance_fingerprint", None)
        if len(pfp) != 64: reasons.append("validation_provenance_fingerprint_missing")
        elif _h(_c(pm)) != pfp: reasons.append("validation_provenance_fingerprint_mismatch")
        if e.get("outcome") not in {"success", "failure"}: reasons.append("outcome_invalid")
        for k in ("learning_signal_ready", "safe_for_future_proposal_ranking", "journal_only"):
            if e.get(k) is not True: reasons.append(k + "_required")
        for k in ("network_action_performed", "repository_action_performed", "code_modified", "project_command_executed", "staging_performed", "commit_created", "push_performed", "merge_performed", "promotion_performed"):
            if e.get(k) is not False: reasons.append(k + "_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @classmethod
    def verify_store(cls, path):
        p = Path(path)
        if not p.exists(): return Verification(True, ())
        reasons = []; prev = cls.GENESIS; seen = set(); seq = 1
        for n, raw in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            try: r = json.loads(raw)
            except json.JSONDecodeError:
                reasons.append(f"line_{n}:invalid_json"); continue
            local = []
            if r.get("sequence") != seq: local.append("sequence_mismatch")
            if r.get("previous_record_hash") != prev: local.append("previous_record_hash_mismatch")
            local.extend(cls._verify_entry(r.get("entry")))
            efp = str(dict(r.get("entry") or {}).get("evolution_journal_fingerprint") or "")
            if efp in seen: local.append("duplicate_journal_entry")
            seen.add(efp)
            rh = str(r.get("record_hash") or "")
            m = dict(r); m.pop("record_hash", None)
            if len(rh) != 64: local.append("record_hash_missing")
            elif _h(_c(m)) != rh: local.append("record_hash_mismatch")
            reasons.extend(f"line_{n}:{x}" for x in local)
            if not local: prev = rh
            seq += 1
        return Verification(not reasons, tuple(reasons))

    @classmethod
    def append(cls, path, entry):
        p = Path(path).expanduser().resolve()
        reasons = list(cls._verify_entry(entry)) + list(cls.verify_store(p).reasons)
        if reasons: raise ValidationJournalPersistenceBridgeError("|".join(dict.fromkeys(reasons)))
        p.parent.mkdir(parents=True, exist_ok=True)
        records = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []
        incoming = str(entry["evolution_journal_fingerprint"])
        if any(str(r["entry"].get("evolution_journal_fingerprint")) == incoming for r in records):
            raise ValidationJournalPersistenceBridgeError("duplicate_journal_entry")
        prov = entry["validation_provenance"]
        record = {"schema_version":1,"record_kind":"zoeos_validation_journal_persistence_record","sequence":len(records)+1,"previous_record_hash":records[-1]["record_hash"] if records else cls.GENESIS,"entry":dict(entry),"exact_head_sha":prov["exact_head_sha"],"validation_run_id":prov["validation_run_id"],"validation_run_number":prov["validation_run_number"]}
        record["record_hash"] = _h(_c(record))
        payload = (p.read_bytes() if p.exists() else b"") + (json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")
        fd, tmp_name = tempfile.mkstemp(prefix=".zoeos-validation-journal-", dir=str(p.parent)); tmp = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(payload); fh.flush(); os.fsync(fh.fileno())
            os.replace(tmp, p)
        finally:
            if tmp.exists(): tmp.unlink()
        verified = cls.verify_store(p)
        if not verified.ok: raise ValidationJournalPersistenceBridgeError("post_append_verification_failed:" + "|".join(verified.reasons))
        receipt = {"schema_version":1,"record_kind":"zoeos_validation_journal_persistence_receipt","sequence":record["sequence"],"record_hash":record["record_hash"],"evolution_journal_fingerprint":incoming,"exact_head_sha":record["exact_head_sha"],"validation_run_id":record["validation_run_id"],"validation_run_number":record["validation_run_number"],"store_verified_after_append":True,"proposal_reducer_input_ready":True,"persistence_only":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"merge_performed":False,"promotion_performed":False}
        receipt["persistence_receipt_fingerprint"] = _h(_c(receipt))
        return receipt
