from __future__ import annotations
from dataclasses import dataclass, asdict
from collections import Counter, defaultdict
import hashlib, json

class VerifiedReducerBridgeError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)

def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
def _sha256(value): return hashlib.sha256(value).hexdigest()

class VerifiedReducerBridge:
    @staticmethod
    def _verify_entry(entry):
        e=dict(entry or {}); reasons=[]
        fp=str(e.get("evolution_journal_fingerprint") or "")
        material=dict(e); material.pop("evolution_journal_fingerprint",None)
        if e.get("schema_version")!=1: reasons.append("journal_schema_version")
        if len(fp)!=64: reasons.append("evolution_journal_fingerprint_missing")
        elif _sha256(_canonical(material))!=fp: reasons.append("evolution_journal_fingerprint_mismatch")
        prov=dict(e.get("validation_provenance") or {})
        pfp=str(prov.get("validation_provenance_fingerprint") or "")
        pmaterial=dict(prov); pmaterial.pop("validation_provenance_fingerprint",None)
        if len(pfp)!=64: reasons.append("validation_provenance_fingerprint_missing")
        elif _sha256(_canonical(pmaterial))!=pfp: reasons.append("validation_provenance_fingerprint_mismatch")
        if e.get("outcome") not in {"success","failure"}: reasons.append("outcome_invalid")
        if not e.get("component"): reasons.append("component_required")
        if not e.get("lesson"): reasons.append("lesson_required")
        if not e.get("next_safe_step"): reasons.append("next_safe_step_required")
        if not 0 <= float(e.get("confidence_after",-1)) <= 1: reasons.append("confidence_after_invalid")
        for key in ("learning_signal_ready","safe_for_future_proposal_ranking","journal_only"):
            if e.get(key) is not True: reasons.append(key+"_required")
        for key in ("network_action_performed","repository_action_performed","code_modified","project_command_executed","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if e.get(key) is not False: reasons.append(key+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _verify_input(packet):
        p=dict(packet or {}); reasons=[]
        fp=str(p.get("reducer_input_fingerprint") or "")
        material=dict(p); material.pop("reducer_input_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("reducer_input_schema_version")
        if len(fp)!=64: reasons.append("reducer_input_fingerprint_missing")
        elif _sha256(_canonical(material))!=fp: reasons.append("reducer_input_fingerprint_mismatch")
        entries=list(p.get("entries") or [])
        fingerprints=list(p.get("journal_fingerprints") or [])
        if int(p.get("entry_count") or 0)!=len(entries): reasons.append("entry_count_mismatch")
        if len(entries)!=len(fingerprints): reasons.append("journal_fingerprint_count_mismatch")
        for key in ("source_store_verified","entry_order_preserved","canonical_entries_unchanged","reducer_ready","read_only"):
            if p.get(key) is not True: reasons.append(key+"_required")
        for key in ("network_action_performed","repository_action_performed","project_command_executed","code_modified"):
            if p.get(key) is not False: reasons.append(key+"_must_be_false")
        seen=set()
        for idx,entry in enumerate(entries):
            reasons.extend(f"entry_{idx}:{x}" for x in VerifiedReducerBridge._verify_entry(entry))
            efp=str(entry.get("evolution_journal_fingerprint") or "")
            if idx < len(fingerprints) and efp!=fingerprints[idx]:
                reasons.append(f"entry_{idx}:journal_fingerprint_order_mismatch")
            if efp in seen: reasons.append(f"entry_{idx}:duplicate_journal_entry")
            seen.add(efp)
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _trend(values):
        if len(values)<2: return "insufficient_history", 0.0
        delta=round(values[-1]-values[0],6)
        if delta>0.02: return "improving", delta
        if delta<-0.02: return "declining", delta
        return "stable", delta

    def reduce(self, packet, *, component_version):
        p=dict(packet or {})
        reasons=list(self._verify_input(p))
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise VerifiedReducerBridgeError("|".join(reasons))

        rows=[dict(x) for x in p["entries"]]
        total=len(rows)
        successes=sum(r["outcome"]=="success" for r in rows)
        failures=sum(r["outcome"]=="failure" for r in rows)
        conf=[float(r["confidence_after"]) for r in rows]
        trend,delta=self._trend(conf)
        lessons=Counter(str(r["lesson"]).strip() for r in rows)
        next_steps=Counter(str(r["next_safe_step"]).strip() for r in rows)
        failed_checks=Counter(str(check) for r in rows for check in (r.get("failed_checks") or []))
        component_counts=defaultdict(lambda:{"success":0,"failure":0})
        for r in rows: component_counts[r["component"]][r["outcome"]]+=1
        component_reliability={}
        for name,counts in sorted(component_counts.items()):
            ct=counts["success"]+counts["failure"]
            component_reliability[name]={**counts,"reliability":round(counts["success"]/ct if ct else 0.0,6)}
        repeated_lessons=[{"lesson":k,"count":v} for k,v in sorted(lessons.items(),key=lambda x:(-x[1],x[0])) if v>1][:10]
        failure_clusters=[{"failed_check":k,"count":v} for k,v in sorted(failed_checks.items(),key=lambda x:(-x[1],x[0])) if v>0][:10]
        recurring_next_steps=[{"next_safe_step":k,"count":v} for k,v in sorted(next_steps.items(),key=lambda x:(-x[1],x[0])) if v>1][:10]
        risk=min(1.0,round(failures/max(1,total)+max(0.0,-delta)+min(0.15,0.02*sum(x["count"] for x in failure_clusters)),6))
        result={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_verified_reducer_bridge_output","source_reducer_input_fingerprint":p["reducer_input_fingerprint"],"source_chain_tip_record_hash":p["chain_tip_record_hash"],"journal_fingerprints":list(p["journal_fingerprints"]),"entry_count":total,"outcomes":{"successes":successes,"failures":failures,"success_rate":round(successes/total,6),"failure_rate":round(failures/total,6)},"confidence":{"first":round(conf[0],6),"last":round(conf[-1],6),"mean":round(sum(conf)/total,6),"trend":trend,"delta":delta},"repeated_lessons":repeated_lessons,"failure_clusters":failure_clusters,"recurring_next_steps":recurring_next_steps,"component_reliability":component_reliability,"proposal_risk_signal":risk,"proposal_features_ready":True,"source_entries_independently_reverified":True,"reduction_only":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"code_modified":False}
        result["verified_reducer_output_fingerprint"]=_sha256(_canonical(result))
        return result

    @staticmethod
    def verify(result):
        r=dict(result or {}); reasons=[]
        fp=str(r.get("verified_reducer_output_fingerprint") or "")
        material=dict(r); material.pop("verified_reducer_output_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("verified_reducer_output_fingerprint_missing")
        elif _sha256(_canonical(material))!=fp: reasons.append("verified_reducer_output_fingerprint_mismatch")
        if int(r.get("entry_count") or 0)<=0: reasons.append("entry_count_required")
        if not 0 <= float(r.get("proposal_risk_signal",-1)) <= 1: reasons.append("proposal_risk_signal_invalid")
        for key in ("proposal_features_ready","source_entries_independently_reverified","reduction_only"):
            if r.get(key) is not True: reasons.append(key+"_required")
        for key in ("network_action_performed","repository_action_performed","project_command_executed","code_modified"):
            if r.get(key) is not False: reasons.append(key+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
