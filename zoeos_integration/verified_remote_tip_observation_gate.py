from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json,subprocess

class VerifiedRemoteTipObservationGateError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()

class VerifiedRemoteTipObservationGate:
    @staticmethod
    def _verify_preparation(a):
        a=dict(a or {}); reasons=[]
        fp=str(a.get("push_preparation_fingerprint") or ""); m=dict(a); m.pop("push_preparation_fingerprint",None)
        if a.get("schema_version")!=1: reasons.append("preparation_schema_version")
        if len(fp)!=64: reasons.append("push_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("push_preparation_fingerprint_mismatch")
        for k in ("remote_name","remote_url","target_branch","commit_sha","previous_head"):
            if not str(a.get(k) or "").strip(): reasons.append(k+"_required")
        for k in ("exact_local_head_verified","current_branch_verified","clean_repository_verified","remote_identity_verified","protected_target_branch_rejected","non_force_push_only","remote_tip_observation_required_next","preparation_only"):
            if a.get(k) is not True: reasons.append(k+"_required")
        if a.get("push_execution_authorized") is not False: reasons.append("push_execution_authorized_must_be_false")
        for k in ("network_action_performed","repository_action_performed","project_command_executed","push_performed","force_push_used","merge_performed","promotion_performed"):
            if a.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _ls_remote(url,branch):
        p=subprocess.run(["git","ls-remote","--heads",url,f"refs/heads/{branch}"],capture_output=True,text=True)
        if p.returncode: raise VerifiedRemoteTipObservationGateError("remote_observation_failed:"+p.stderr.strip())
        rows=[x for x in p.stdout.splitlines() if x.strip()]
        if len(rows)>1: raise VerifiedRemoteTipObservationGateError("remote_tip_ambiguous")
        return rows[0].split()[0] if rows else None

    def observe(self,preparation,*,component_version):
        a=dict(preparation or {}); reasons=list(self._verify_preparation(a))
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        if reasons: raise VerifiedRemoteTipObservationGateError("|".join(dict.fromkeys(reasons)))
        tip=self._ls_remote(a["remote_url"],a["target_branch"])
        if tip is not None and tip!=a["previous_head"]:
            raise VerifiedRemoteTipObservationGateError("remote_tip_stale_or_advanced")
        o={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_verified_remote_tip_observation","source_push_preparation_fingerprint":a["push_preparation_fingerprint"],"candidate_id":a["candidate_id"],"commit_sha":a["commit_sha"],"previous_head":a["previous_head"],"remote_name":a["remote_name"],"remote_url":a["remote_url"],"target_branch":a["target_branch"],"remote_branch_exists":tip is not None,"remote_tip_sha":tip,"remote_tip_matches_expected_previous_head":tip==a["previous_head"] if tip is not None else False,"remote_branch_absent":tip is None,"fresh_remote_tip_observation":True,"non_force_push_permitted_next":True,"push_execution_authorized":False,"observation_only":True,"network_read_performed":True,"network_write_performed":False,"repository_action_performed":False,"project_command_executed":False,"push_performed":False,"force_push_used":False,"branch_deleted":False,"merge_performed":False,"promotion_performed":False}
        o["remote_tip_observation_fingerprint"]=_h(_c(o)); return o

    @staticmethod
    def verify(o):
        o=dict(o or {}); reasons=[]
        fp=str(o.get("remote_tip_observation_fingerprint") or ""); m=dict(o); m.pop("remote_tip_observation_fingerprint",None)
        if o.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("remote_tip_observation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("remote_tip_observation_fingerprint_mismatch")
        for k in ("fresh_remote_tip_observation","non_force_push_permitted_next","observation_only","network_read_performed"):
            if o.get(k) is not True: reasons.append(k+"_required")
        if o.get("push_execution_authorized") is not False: reasons.append("push_execution_authorized_must_be_false")
        for k in ("network_write_performed","repository_action_performed","project_command_executed","push_performed","force_push_used","branch_deleted","merge_performed","promotion_performed"):
            if o.get(k) is not False: reasons.append(k+"_must_be_false")
        if bool(o.get("remote_branch_exists"))==bool(o.get("remote_branch_absent")): reasons.append("remote_branch_state_invalid")
        if o.get("remote_branch_exists") and o.get("remote_tip_matches_expected_previous_head") is not True: reasons.append("remote_tip_match_required")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
