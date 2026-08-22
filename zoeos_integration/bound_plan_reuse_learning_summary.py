from __future__ import annotations
import hashlib, json
from collections import Counter

class BoundPlanReuseLearningSummaryError(ValueError): pass

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
def _h(v): return hashlib.sha256(_c(v)).hexdigest()

class BoundPlanReuseLearningSummary:
    """Aggregate verified reuse-learning records into bounded proposal guidance."""
    @staticmethod
    def verify_record(record):
        v=dict(record or {}); fp=str(v.get("bound_plan_reuse_learning_fingerprint") or "")
        u=dict(v); u.pop("bound_plan_reuse_learning_fingerprint",None)
        if v.get("schema_version")!=1 or v.get("record_kind")!="zoeos_bound_plan_reuse_learning_record": return False
        if len(fp)!=64 or _h(u)!=fp or v.get("learning_only") is not True: return False
        if (v.get("success_delta"),v.get("failure_delta")) not in ((1,0),(0,1)): return False
        if not v.get("reusable_lessons"): return False
        if v.get("outcome")=="reused" and v.get("blocker_reasons"): return False
        if v.get("outcome")=="invalidated" and not v.get("blocker_reasons"): return False
        return all(v.get(k) is False for k in ("execution_authorized","repository_mutation_authorized","network_authorized","project_command_authorized","push_authorized","merge_authorized","release_authorized","promotion_authorized"))

    def summarize(self, records, *, component_version):
        rows=list(records or [])
        if not rows: raise BoundPlanReuseLearningSummaryError("records_required")
        if any(not self.verify_record(r) for r in rows): raise BoundPlanReuseLearningSummaryError("unverified_learning_record")
        version=str(component_version or "").strip()
        if not version: raise BoundPlanReuseLearningSummaryError("component_version_required")
        fps=[r["bound_plan_reuse_learning_fingerprint"] for r in rows]
        if len(set(fps))!=len(fps): raise BoundPlanReuseLearningSummaryError("duplicate_learning_record")
        successes=sum(int(r["success_delta"]) for r in rows); failures=sum(int(r["failure_delta"]) for r in rows)
        blockers=Counter(b for r in rows for b in r.get("blocker_reasons",[]))
        lessons=sorted({x for r in rows for x in r.get("reusable_lessons",[]) if str(x).strip()})
        ranked=[{"reason":reason,"count":count} for reason,count in sorted(blockers.items(),key=lambda x:(-x[1],x[0]))]
        guidance=[]
        if ranked: guidance.append(f"Address most frequent bound-plan blocker first: {ranked[0]['reason']} ({ranked[0]['count']} observed).")
        if successes: guidance.append("Preserve exact snapshot binding when clean unchanged reuse succeeds.")
        out={"schema_version":1,"component_version":version,"record_kind":"zoeos_bound_plan_reuse_learning_summary","source_record_count":len(rows),"source_learning_fingerprints":sorted(fps),"success_count":successes,"failure_count":failures,"ranked_blockers":ranked,"reusable_lessons":lessons,"proposal_guidance":" ".join(guidance),"summary_only":True,"execution_authorized":False,"repository_mutation_authorized":False,"network_authorized":False,"project_command_authorized":False,"push_authorized":False,"merge_authorized":False,"release_authorized":False,"promotion_authorized":False}
        out["bound_plan_reuse_learning_summary_fingerprint"]=_h(out); return out

    @staticmethod
    def verify(summary):
        v=dict(summary or {}); fp=str(v.get("bound_plan_reuse_learning_summary_fingerprint") or "")
        u=dict(v); u.pop("bound_plan_reuse_learning_summary_fingerprint",None)
        if v.get("schema_version")!=1 or v.get("record_kind")!="zoeos_bound_plan_reuse_learning_summary": return False
        if len(fp)!=64 or _h(u)!=fp or v.get("summary_only") is not True: return False
        n=int(v.get("source_record_count") or 0); s=int(v.get("success_count") or 0); f=int(v.get("failure_count") or 0)
        if n<=0 or s+f!=n or n!=len(v.get("source_learning_fingerprints") or []): return False
        if len(set(v.get("source_learning_fingerprints") or []))!=n or not v.get("reusable_lessons"): return False
        return all(v.get(k) is False for k in ("execution_authorized","repository_mutation_authorized","network_authorized","project_command_authorized","push_authorized","merge_authorized","release_authorized","promotion_authorized"))
