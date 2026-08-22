from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
class RestartSafeAppendAuthorizationError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
def _h(v): return hashlib.sha256(v).hexdigest()
class RestartSafeAppendAuthorization:
    @staticmethod
    def _verify_extension(p):
        p=dict(p or {}); r=[]; fp=str(p.get("history_extension_fingerprint") or ""); m=dict(p); m.pop("history_extension_fingerprint",None)
        if p.get("schema_version")!=1:r.append("extension_schema_version")
        if len(fp)!=64:r.append("history_extension_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("history_extension_fingerprint_mismatch")
        if p.get("all_indexed_generations_verified") is not True:r.append("all_generations_verified_required")
        if p.get("extension_allowed") is not True:r.append("extension_allowed_required")
        if int(p.get("next_generation") or 0)<=int(p.get("current_latest_generation") or 0):r.append("next_generation_must_increase")
        return tuple(dict.fromkeys(r))
    @staticmethod
    def _verify_gate(g):
        g=dict(g or {}); r=[]; fp=str(g.get("authorization_gate_fingerprint") or ""); m=dict(g); m.pop("authorization_gate_fingerprint",None)
        if g.get("schema_version")!=1:r.append("gate_schema_version")
        if len(fp)!=64:r.append("authorization_gate_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("authorization_gate_fingerprint_mismatch")
        for k in ("authorization_is_unconsumed","persisted_ledger_verified","authorization_issue_permitted","decision_advisory_only"):
            if g.get(k) is not True:r.append(k+"_required")
        if len(str(g.get("authorization_fingerprint") or ""))!=64:r.append("authorization_fingerprint_required")
        if len(str(g.get("consumption_ledger_fingerprint") or ""))!=64:r.append("consumption_ledger_fingerprint_required")
        return tuple(dict.fromkeys(r))
    def build(self,extension_preparation,ledger_gate_permit,*,state_fingerprint,component_version):
        ext=dict(extension_preparation or {}); gate=dict(ledger_gate_permit or {}); reasons=list(self._verify_extension(ext))+list(self._verify_gate(gate)); state_fp=str(state_fingerprint or "").strip()
        if len(state_fp)!=64:reasons.append("state_fingerprint_required")
        if not str(component_version or "").strip():reasons.append("component_version_required")
        ident={"history_extension_fingerprint":str(ext.get("history_extension_fingerprint") or ""),"requested_generation":int(ext.get("next_generation") or 0),"state_fingerprint":state_fp}; candidate_fp=_h(_c(ident))
        if gate.get("authorization_fingerprint")!=candidate_fp:reasons.append("persisted_gate_authorization_identity_mismatch")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise RestartSafeAppendAuthorizationError("|".join(reasons))
        out={"schema_version":1,"component_version":str(component_version),"authorization_kind":"restart_safe_extension_bound_history_append","history_extension_fingerprint":ext["history_extension_fingerprint"],"authorization_gate_fingerprint":gate["authorization_gate_fingerprint"],"consumption_ledger_fingerprint":gate["consumption_ledger_fingerprint"],"ledger_artifact_sha256":gate["ledger_artifact_sha256"],"requested_generation":int(ext["next_generation"]),"current_latest_generation":int(ext["current_latest_generation"]),"state_fingerprint":state_fp,"authorization_identity_fingerprint":candidate_fp,"persisted_replay_protection_verified":True,"authorization_is_unconsumed":True,"single_append_scope":True,"writer_revalidation_required":True,"file_mutation_performed":False,"repository_action_performed":False,"promotion_performed":False}
        out["restart_safe_append_authorization_fingerprint"]=_h(_c(out)); return out
    @staticmethod
    def verify(o):
        o=dict(o or {}); r=[]; fp=str(o.get("restart_safe_append_authorization_fingerprint") or ""); m=dict(o); m.pop("restart_safe_append_authorization_fingerprint",None)
        if o.get("schema_version")!=1:r.append("schema_version")
        if len(fp)!=64:r.append("restart_safe_append_authorization_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("restart_safe_append_authorization_fingerprint_mismatch")
        if int(o.get("requested_generation") or 0)<=int(o.get("current_latest_generation") or 0):r.append("requested_generation_must_increase")
        for k in ("persisted_replay_protection_verified","authorization_is_unconsumed","single_append_scope","writer_revalidation_required"):
            if o.get(k) is not True:r.append(k+"_required")
        for k in ("file_mutation_performed","repository_action_performed","promotion_performed"):
            if o.get(k) is not False:r.append(k+"_must_be_false")
        return Verification(not r,tuple(dict.fromkeys(r)))
