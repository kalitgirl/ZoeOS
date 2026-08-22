from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json

class PersistedLedgerAuthorizationGateError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()

class PersistedLedgerAuthorizationGate:
    FILE_NAME="single_append_consumption_ledger.json"
    @staticmethod
    def _verify_snapshot(s):
        s=dict(s or {}); reasons=[]
        fp=str(s.get("consumption_ledger_fingerprint") or "")
        m=dict(s); m.pop("consumption_ledger_fingerprint",None)
        if s.get("schema_version")!=1: reasons.append("ledger_schema_version")
        if len(fp)!=64: reasons.append("consumption_ledger_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("consumption_ledger_fingerprint_mismatch")
        entries=list(s.get("entries") or []); seen=set()
        for e in entries:
            auth=str(e.get("history_append_authorization_fingerprint") or "")
            if len(auth)!=64: reasons.append("authorization_fingerprint_required")
            if auth in seen: reasons.append("duplicate_consumed_authorization")
            seen.add(auth)
            if e.get("consumed") is not True: reasons.append("consumed_flag_required")
            if e.get("reusable") is not False: reasons.append("reusable_must_be_false")
        if int(s.get("consumed_count") or 0)!=len(entries): reasons.append("consumed_count_mismatch")
        if s.get("all_entries_non_reusable") is not True: reasons.append("all_entries_non_reusable_required")
        return tuple(dict.fromkeys(reasons))

    def inspect(self,ledger_artifact_path,*,expected_sha256,authorization_fingerprint,component_version):
        path=Path(ledger_artifact_path).expanduser().resolve()
        expected=str(expected_sha256 or "").lower().strip()
        auth=str(authorization_fingerprint or "").lower().strip()
        reasons=[]
        if path.name!=self.FILE_NAME: reasons.append("ledger_artifact_name_mismatch")
        if len(expected)!=64 or any(ch not in "0123456789abcdef" for ch in expected): reasons.append("expected_sha256_required")
        if len(auth)!=64 or any(ch not in "0123456789abcdef" for ch in auth): reasons.append("authorization_fingerprint_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        if not path.is_file(): reasons.append("ledger_artifact_missing")
        if reasons: raise PersistedLedgerAuthorizationGateError("|".join(dict.fromkeys(reasons)))
        raw=path.read_bytes(); actual=_h(raw)
        if actual!=expected: raise PersistedLedgerAuthorizationGateError("ledger_artifact_checksum_mismatch")
        try: artifact=json.loads(raw.decode())
        except Exception as exc: raise PersistedLedgerAuthorizationGateError("ledger_artifact_json_invalid") from exc
        reasons=[]
        if artifact.get("schema_version")!=1: reasons.append("artifact_schema_version")
        if artifact.get("artifact_kind")!="single_append_consumption_ledger": reasons.append("artifact_kind_mismatch")
        if artifact.get("atomic_replace_required") is not True: reasons.append("atomic_replace_contract_missing")
        if artifact.get("checksum_verification_required") is not True: reasons.append("checksum_contract_missing")
        if artifact.get("repository_action_allowed") is not False: reasons.append("repository_action_contract_invalid")
        if artifact.get("promotion_allowed") is not False: reasons.append("promotion_contract_invalid")
        snapshot=dict(artifact.get("snapshot") or {})
        reasons.extend(self._verify_snapshot(snapshot))
        if artifact.get("source_ledger_fingerprint")!=snapshot.get("consumption_ledger_fingerprint"):
            reasons.append("source_ledger_fingerprint_mismatch")
        consumed={str(e.get("history_append_authorization_fingerprint") or "") for e in snapshot.get("entries") or []}
        if auth in consumed: reasons.append("authorization_already_consumed")
        if reasons: raise PersistedLedgerAuthorizationGateError("|".join(dict.fromkeys(reasons)))
        permit={"schema_version":1,"component_version":str(component_version),
                "decision_kind":"persisted_consumption_ledger_authorization_gate",
                "ledger_artifact_sha256":actual,
                "consumption_ledger_fingerprint":snapshot["consumption_ledger_fingerprint"],
                "authorization_fingerprint":auth,
                "consumed_count":int(snapshot.get("consumed_count") or 0),
                "authorization_is_unconsumed":True,"persisted_ledger_verified":True,
                "authorization_issue_permitted":True,"decision_advisory_only":True,
                "file_mutation_performed":False,"repository_action_performed":False,
                "commands_executed":False,"promotion_performed":False}
        permit["authorization_gate_fingerprint"]=_h(_c(permit))
        return permit

    @staticmethod
    def verify(p):
        p=dict(p or {}); reasons=[]
        fp=str(p.get("authorization_gate_fingerprint") or "")
        m=dict(p); m.pop("authorization_gate_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("authorization_gate_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("authorization_gate_fingerprint_mismatch")
        for k in ("ledger_artifact_sha256","consumption_ledger_fingerprint","authorization_fingerprint"):
            if len(str(p.get(k) or ""))!=64: reasons.append(k+"_required")
        for k in ("authorization_is_unconsumed","persisted_ledger_verified","authorization_issue_permitted","decision_advisory_only"):
            if p.get(k) is not True: reasons.append(k+"_required")
        for k in ("file_mutation_performed","repository_action_performed","commands_executed","promotion_performed"):
            if p.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
