from __future__ import annotations
from dataclasses import dataclass,asdict
from collections import Counter,defaultdict
import hashlib,json

class EvolutionJournalReaderReducerError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()

class EvolutionJournalReaderReducer:
    @staticmethod
    def _verify_entry(e):
        e=dict(e or {}); reasons=[]
        fp=str(e.get("evolution_journal_fingerprint") or "")
        m=dict(e); m.pop("evolution_journal_fingerprint",None)
        if e.get("schema_version")!=1: reasons.append("journal_schema_version")
        if len(fp)!=64: reasons.append("journal_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("journal_fingerprint_mismatch")
        if e.get("outcome") not in {"success","failure","rollback"}: reasons.append("journal_outcome_invalid")
        if not e.get("component"): reasons.append("journal_component_required")
        if not e.get("tests_run"): reasons.append("journal_tests_required")
        if not e.get("lesson"): reasons.append("journal_lesson_required")
        if not e.get("next_safe_step"): reasons.append("journal_next_safe_step_required")
        if not 0<=float(e.get("confidence_after",-1))<=1: reasons.append("journal_confidence_after_invalid")
        for k in ("learning_signal_ready","safe_for_future_proposal_ranking","journal_only"):
            if e.get(k) is not True: reasons.append(k+"_required")
        for k in ("repository_action_performed","code_modified","project_command_executed","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if e.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _trend(values):
        if len(values)<2: return "insufficient_history",0.0
        delta=round(values[-1]-values[0],6)
        if delta>0.02: return "improving",delta
        if delta<-0.02: return "declining",delta
        return "stable",delta

    def reduce(self,entries,*,component_version):
        rows=[dict(x or {}) for x in (entries or [])]; reasons=[]
        if not rows: reasons.append("journal_entries_required")
        if len(rows)>2048: reasons.append("journal_history_too_large")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        fps=set()
        for row in rows:
            reasons.extend(self._verify_entry(row))
            fp=str(row.get("evolution_journal_fingerprint") or "")
            if fp in fps: reasons.append("duplicate_journal_entry")
            fps.add(fp)
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise EvolutionJournalReaderReducerError("|".join(reasons))
        success=sum(r["outcome"]=="success" for r in rows); failure=sum(r["outcome"]=="failure" for r in rows); rollback=sum(r["outcome"]=="rollback" for r in rows); total=len(rows)
        conf=[float(r["confidence_after"]) for r in rows]
        trend,delta=self._trend(conf)
        lessons=Counter(str(r["lesson"]).strip() for r in rows)
        next_steps=Counter(str(r["next_safe_step"]).strip() for r in rows)
        failures=Counter(check for r in rows for check in (r.get("failed_checks") or []))
        comp=defaultdict(lambda:{"success":0,"failure":0,"rollback":0})
        for row in rows: comp[row["component"]][row["outcome"]]+=1
        reliability={}
        for name,counts in sorted(comp.items()):
            ct=sum(counts.values()); neg=counts["failure"]+1.5*counts["rollback"]
            reliability[name]={**counts,"reliability":round(max(0.0,1.0-neg/max(1,ct)),6)}
        repeated=[{"lesson":k,"count":v} for k,v in sorted(lessons.items(),key=lambda x:(-x[1],x[0])) if v>1][:10]
        clusters=[{"failed_check":k,"count":v} for k,v in sorted(failures.items(),key=lambda x:(-x[1],x[0])) if v>0][:10]
        recurring=[{"next_safe_step":k,"count":v} for k,v in sorted(next_steps.items(),key=lambda x:(-x[1],x[0])) if v>1][:10]
        risk=min(1.0,round((failure+1.5*rollback)/max(1,total)+max(0.0,-delta),6))
        out={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_evolution_journal_reduction","journal_entry_count":total,"journal_fingerprints":sorted(fps),
             "outcomes":{"successes":success,"failures":failure,"rollbacks":rollback,"success_rate":round(success/total,6),"failure_rate":round(failure/total,6),"rollback_rate":round(rollback/total,6)},
             "confidence":{"first":round(conf[0],6),"last":round(conf[-1],6),"mean":round(sum(conf)/total,6),"trend":trend,"delta":delta},
             "repeated_lessons":repeated,"failure_clusters":clusters,"recurring_next_steps":recurring,"component_reliability":reliability,"proposal_risk_signal":risk,
             "reducer_output_is_advisory_only":True,"requires_independent_proposal_validation":True,"repository_action_performed":False,"code_modified":False,
             "project_command_executed":False,"branch_created":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
        out["evolution_reduction_fingerprint"]=_h(_c(out)); return out

    @staticmethod
    def verify(s):
        s=dict(s or {}); reasons=[]
        fp=str(s.get("evolution_reduction_fingerprint") or "")
        m=dict(s); m.pop("evolution_reduction_fingerprint",None)
        if s.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("evolution_reduction_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("evolution_reduction_fingerprint_mismatch")
        if int(s.get("journal_entry_count") or 0)<=0: reasons.append("journal_entry_count_required")
        if not s.get("journal_fingerprints"): reasons.append("journal_fingerprints_required")
        if not 0<=float(s.get("proposal_risk_signal",-1))<=1: reasons.append("proposal_risk_signal_invalid")
        for k in ("reducer_output_is_advisory_only","requires_independent_proposal_validation"):
            if s.get(k) is not True: reasons.append(k+"_required")
        for k in ("repository_action_performed","code_modified","project_command_executed","branch_created","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if s.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
