from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class SingleAppendConsumptionLedgerError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()

def _h(v):
    return hashlib.sha256(v).hexdigest()

class SingleAppendConsumptionLedger:
    def __init__(self, *, capacity=128):
        self.capacity = int(capacity)
        if self.capacity < 1 or self.capacity > 4096:
            raise SingleAppendConsumptionLedgerError("capacity_must_be_between_1_and_4096")
        self._entries = {}

    @staticmethod
    def _verify_authorization(a):
        a = dict(a or {}); reasons=[]
        fp = str(a.get("history_append_authorization_fingerprint") or "")
        m = dict(a); m.pop("history_append_authorization_fingerprint", None)
        if a.get("schema_version") != 1: reasons.append("authorization_schema_version")
        if len(fp) != 64: reasons.append("history_append_authorization_fingerprint_missing")
        elif _h(_c(m)) != fp: reasons.append("history_append_authorization_fingerprint_mismatch")
        if a.get("append_allowed") is not True: reasons.append("append_allowed_required")
        if a.get("authorization_is_single_append_scope") is not True: reasons.append("single_append_scope_required")
        if a.get("requires_writer_revalidation") is not True: reasons.append("writer_revalidation_required")
        if len(str(a.get("state_fingerprint") or "")) != 64: reasons.append("authorized_state_fingerprint_required")
        if int(a.get("requested_generation") or 0) <= 0: reasons.append("authorized_generation_required")
        for k in ("file_mutation_performed","repository_action_performed","commands_executed","staging_performed","push_performed","merge_performed","promotion_performed"):
            if a.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _verify_writer_receipt(r):
        r = dict(r or {}); reasons=[]
        fp = str(r.get("authorization_bound_write_fingerprint") or "")
        m = dict(r); m.pop("authorization_bound_write_fingerprint", None)
        if r.get("schema_version") != 1: reasons.append("writer_receipt_schema_version")
        if len(fp) != 64: reasons.append("authorization_bound_write_fingerprint_missing")
        elif _h(_c(m)) != fp: reasons.append("authorization_bound_write_fingerprint_mismatch")
        for k in ("history_append_authorization_fingerprint","history_extension_fingerprint","state_fingerprint","writer_receipt_fingerprint"):
            if len(str(r.get(k) or "")) != 64: reasons.append(k+"_required")
        for k in ("writer_revalidation_performed","authorization_generation_matched","authorization_state_fingerprint_matched","bounded_writer_completed"):
            if r.get(k) is not True: reasons.append(k+"_required")
        if r.get("file_mutation_scope") != "dedicated_state_history_only": reasons.append("file_mutation_scope_mismatch")
        for k in ("repository_action_performed","git_command_executed","staging_performed","push_performed","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def consume(self, authorization, writer_receipt, *, component_version):
        a = dict(authorization or {}); r = dict(writer_receipt or {})
        reasons = list(self._verify_authorization(a)) + list(self._verify_writer_receipt(r))
        auth_fp = str(a.get("history_append_authorization_fingerprint") or "")
        if r.get("history_append_authorization_fingerprint") != auth_fp:
            reasons.append("writer_receipt_authorization_mismatch")
        if int(r.get("generation") or 0) != int(a.get("requested_generation") or 0):
            reasons.append("writer_receipt_generation_mismatch")
        if str(r.get("state_fingerprint") or "") != str(a.get("state_fingerprint") or ""):
            reasons.append("writer_receipt_state_fingerprint_mismatch")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        if auth_fp in self._entries: reasons.append("authorization_already_consumed")
        if len(self._entries) >= self.capacity: reasons.append("consumption_ledger_capacity_reached")
        reasons = tuple(dict.fromkeys(reasons))
        if reasons: raise SingleAppendConsumptionLedgerError("|".join(reasons))

        identity = {
            "history_append_authorization_fingerprint": auth_fp,
            "authorization_bound_write_fingerprint": r["authorization_bound_write_fingerprint"],
            "generation": int(r["generation"]),
            "state_fingerprint": str(r["state_fingerprint"]),
        }
        entry = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "single_append_authorization_consumption",
            **identity,
            "consumed": True,
            "reusable": False,
            "consumption_evidence_only": True,
            "file_mutation_performed": False,
            "repository_action_performed": False,
            "commands_executed": False,
            "staging_performed": False,
            "push_performed": False,
            "merge_performed": False,
            "promotion_performed": False,
            "dedupe_key": _h(_c(identity)),
        }
        entry["consumption_fingerprint"] = _h(_c(entry))
        self._entries[auth_fp] = entry
        return dict(entry)

    def snapshot(self):
        entries = sorted(self._entries.values(), key=lambda x: (int(x["generation"]), x["history_append_authorization_fingerprint"]))
        s = {
            "schema_version": 1,
            "capacity": self.capacity,
            "consumed_count": len(entries),
            "entries": entries,
            "all_entries_non_reusable": all(x.get("reusable") is False for x in entries),
            "file_mutation_performed": False,
            "repository_action_performed": False,
            "promotion_performed": False,
        }
        s["consumption_ledger_fingerprint"] = _h(_c(s))
        return s

    @staticmethod
    def verify_snapshot(s):
        s = dict(s or {}); reasons=[]
        fp = str(s.get("consumption_ledger_fingerprint") or "")
        m = dict(s); m.pop("consumption_ledger_fingerprint", None)
        if s.get("schema_version") != 1: reasons.append("schema_version")
        if len(fp) != 64: reasons.append("consumption_ledger_fingerprint_missing")
        elif _h(_c(m)) != fp: reasons.append("consumption_ledger_fingerprint_mismatch")
        seen=set()
        for e in s.get("entries") or []:
            auth = str(e.get("history_append_authorization_fingerprint") or "")
            if auth in seen: reasons.append("duplicate_consumed_authorization")
            seen.add(auth)
            if e.get("consumed") is not True: reasons.append("consumed_flag_required")
            if e.get("reusable") is not False: reasons.append("reusable_must_be_false")
        if s.get("all_entries_non_reusable") is not True: reasons.append("all_entries_non_reusable_required")
        for k in ("file_mutation_performed","repository_action_performed","promotion_performed"):
            if s.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
