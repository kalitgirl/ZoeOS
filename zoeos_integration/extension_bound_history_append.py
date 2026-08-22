from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class ExtensionBoundHistoryAppendError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)

def _canonical(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class ExtensionBoundHistoryAppend:
    @staticmethod
    def verify_extension_preparation(prep):
        p=dict(prep or {}); reasons=[]
        fp=str(p.get("history_extension_fingerprint") or "")
        m=dict(p); m.pop("history_extension_fingerprint", None)
        if p.get("schema_version") != 1: reasons.append("extension_schema_version")
        if len(fp) != 64: reasons.append("history_extension_fingerprint_missing")
        elif _sha(_canonical(m)) != fp: reasons.append("history_extension_fingerprint_mismatch")
        if p.get("all_indexed_generations_verified") is not True: reasons.append("all_generations_verified_required")
        if p.get("extension_allowed") is not True: reasons.append("extension_allowed_required")
        if p.get("preparation_only") is not True: reasons.append("preparation_only_required")
        current=int(p.get("current_latest_generation") or 0)
        nxt=int(p.get("next_generation") or 0)
        if current <= 0: reasons.append("current_latest_generation_required")
        if nxt <= current: reasons.append("next_generation_must_increase")
        for k in ("file_mutation_performed","repository_action_performed","commands_executed",
                  "staging_performed","push_performed","merge_performed","promotion_performed"):
            if p.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))

    def build(self, extension_preparation, *, requested_generation, state_fingerprint, component_version):
        prep=dict(extension_preparation or {})
        reasons=list(self.verify_extension_preparation(prep).reasons)
        requested=int(requested_generation or 0)
        expected=int(prep.get("next_generation") or 0)
        state_fp=str(state_fingerprint or "").strip()
        if requested != expected: reasons.append("requested_generation_mismatch")
        if len(state_fp) != 64: reasons.append("state_fingerprint_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise ExtensionBoundHistoryAppendError("|".join(reasons))
        identity={"history_extension_fingerprint":prep["history_extension_fingerprint"],
                  "requested_generation":requested,"state_fingerprint":state_fp}
        out={
            "schema_version":1,
            "component_version":str(component_version),
            "authorization_kind":"extension_bound_history_append",
            "history_extension_fingerprint":prep["history_extension_fingerprint"],
            "verified_generation_count":int(prep.get("verified_generation_count") or 0),
            "current_latest_generation":int(prep["current_latest_generation"]),
            "requested_generation":requested,
            "state_fingerprint":state_fp,
            "append_allowed":True,
            "requires_exact_generation_match":True,
            "requires_exact_state_fingerprint":True,
            "requires_writer_revalidation":True,
            "authorization_is_single_append_scope":True,
            "authorization_is_evidence_only":True,
            "file_mutation_performed":False,
            "repository_action_performed":False,
            "commands_executed":False,
            "staging_performed":False,
            "push_performed":False,
            "merge_performed":False,
            "promotion_performed":False,
            "dedupe_key":_sha(_canonical(identity)),
        }
        out["history_append_authorization_fingerprint"]=_sha(_canonical(out))
        return out

    @staticmethod
    def verify(a):
        a=dict(a or {}); reasons=[]
        fp=str(a.get("history_append_authorization_fingerprint") or "")
        m=dict(a); m.pop("history_append_authorization_fingerprint", None)
        if a.get("schema_version") != 1: reasons.append("schema_version")
        if len(fp) != 64: reasons.append("history_append_authorization_fingerprint_missing")
        elif _sha(_canonical(m)) != fp: reasons.append("history_append_authorization_fingerprint_mismatch")
        if len(str(a.get("history_extension_fingerprint") or "")) != 64: reasons.append("history_extension_fingerprint_required")
        if len(str(a.get("state_fingerprint") or "")) != 64: reasons.append("state_fingerprint_required")
        if int(a.get("requested_generation") or 0) <= int(a.get("current_latest_generation") or 0):
            reasons.append("requested_generation_must_increase")
        for k in ("append_allowed","requires_exact_generation_match","requires_exact_state_fingerprint",
                  "requires_writer_revalidation","authorization_is_single_append_scope","authorization_is_evidence_only"):
            if a.get(k) is not True: reasons.append(k+"_required")
        for k in ("file_mutation_performed","repository_action_performed","commands_executed",
                  "staging_performed","push_performed","merge_performed","promotion_performed"):
            if a.get(k) is not False: reasons.append(k+"_must_be_false")
        if len(str(a.get("dedupe_key") or "")) != 64: reasons.append("dedupe_key_required")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
