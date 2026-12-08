"""Deterministic, read-only reflection on execution experience.

Comparisons describe observed outcomes, not causality or permission to edit.
"""
from datetime import datetime, timezone
from math import sqrt
from .experience_memory import summarize, timestamp, DAY, MAX_RECORDS

CHECKS = {
    "permission_missing": "Check required permissions against owner-approved grants; do not broaden grants automatically.",
    "dependency_not_ready": "Check dependency readiness and reproduce the failure without changing permissions.",
    "health_check_not_passing": "Reproduce the health check and isolate the failing prerequisite.",
    "internet_unavailable": "Check connectivity and whether an offline path exists.",
    "TimeoutError": "Measure latency and reproduce the timeout with a bounded workload.",
    "FileNotFoundError": "Check expected inputs and host-resolved paths.",
}


def reflection(report):
    if report.get("truncated"):
        return {"state":"incomplete_evidence","proposals":[],"advisory_only":True}
    candidates=[]
    for row in report["skills"]:
        for issue in row["recurring_issues"]:
            candidates.append({
                "skill":row["skill"],"issue":issue["code"],"observations":issue["count"],
                "hypothesis":"A reproducible prerequisite or runtime problem may explain these outcomes.",
                "next_check":CHECKS.get(issue["code"],"Reproduce the issue using a controlled regression fixture."),
                "evaluation":"Compare distinct closed outcomes in equal pre-change and post-change windows; require a regression test.",
                "approval_required":True,"advisory_only":True,
            })
    candidates.sort(key=lambda r:(-r["observations"],r["skill"],r["issue"]))
    return {"state":"proposals_available" if candidates else "insufficient_recurring_evidence",
            "proposals":candidates[:12],"advisory_only":True}


def _wilson(success,total):
    if not total:
        return None
    p=success/total
    z=1.959963984540054
    denom=1+z*z/total
    center=(p+z*z/(2*total))/denom
    spread=z*sqrt(p*(1-p)/total+z*z/(4*total*total))/denom
    return [max(0,center-spread),min(1,center+spread)]


def compare(records, skill, change_at, *, now=None, days=14, min_attempts=10):
    """Compare symmetric windows around a host-supplied intervention timestamp."""
    if now is None:
        now=datetime.now(timezone.utc).timestamp()
    if type(days) is not int or not 1<=days<=30 or type(min_attempts) is not int or not 10<=min_attempts<=10000:
        raise ValueError("invalid_comparison_policy")
    pivot=timestamp(change_at)
    width=days*DAY
    if pivot+width>now:
        return {"state":"post_window_incomplete","advisory_only":True}
    if len(records)>MAX_RECORDS:
        return {"state":"incomplete_evidence","advisory_only":True}
    # Compare only attempts with receipts wholly contained in one window.
    # Exclude IDs appearing on both sides or outside the comparison window.
    groups={}
    for r in records:
        if not isinstance(r,dict) or r.get("skill_id")!=skill:
            continue
        execution=r.get("execution_id")
        if not isinstance(execution,str):
            continue
        try:
            created=timestamp(r.get("created_at"))
            completed=timestamp(r.get("completed_at"))
        except (ValueError,OverflowError,OSError):
            groups.setdefault(execution,[]).append((None,r))
            continue
        bucket="before" if pivot-width<=created<=completed<pivot else "after" if pivot<=created<=completed<pivot+width else None
        groups.setdefault(execution,[]).append((bucket,r))
    before,after=[],[]
    excluded=0
    for items in groups.values():
        buckets={b for b,_ in items}
        if buckets=={"before"}:
            before.extend(r for _,r in items)
        elif buckets=={"after"}:
            after.extend(r for _,r in items)
        else:
            excluded+=1
    def result(rows,end):
        report=summarize(rows,[skill],now=end)
        counts=report["skills"][0]["outcomes"] if report["skills"] else {}
        success=counts.get("succeeded",0)
        total=sum(counts.get(k,0) for k in ("succeeded","failed","blocked"))
        return {"closed_attempts":total,"reported_successes":success,
                "pending":counts.get("pending",0),"success_fraction":success/total if total else None,
                "wilson_95":_wilson(success,total),"conflicting_attempts":report["conflicting_attempts"],
                "ignored_records":report["ignored_records"]}
    a,b=result(before,pivot),result(after,pivot+width)
    state="insufficient_evidence"
    delta=None
    if a["closed_attempts"]>=min_attempts and b["closed_attempts"]>=min_attempts:
        delta=b["success_fraction"]-a["success_fraction"]
        state="observed_improvement" if b["wilson_95"][0]>a["wilson_95"][1] else "observed_regression" if b["wilson_95"][1]<a["wilson_95"][0] else "inconclusive"
    return {"state":state,"before":a,"after":b,"difference":delta,"window_days":days,
            "excluded_cross_window_attempts":excluded,"advisory_only":True,
            "causal_effect_established":False,"promotion_authorized":False}
