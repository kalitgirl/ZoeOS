"""Read-only, evidence-bounded anticipation of skill execution obstacles."""
from __future__ import annotations

from math import sqrt
from .experience_memory import blocker_code, ERRORS, BLOCKERS

MIN_CLOSED = 10
CHECKS = {
    "permission_missing": "Review the existing owner-approved permission grants.",
    "dependency_not_ready": "Check the registered dependency and its readiness.",
    "health_check_not_passing": "Inspect the backend health check and missing prerequisites.",
    "internet_unavailable": "Check connectivity or an already supported offline approach.",
    "skill_disabled": "Review the skill configuration with the owner.",
    "skill_not_registered": "Check the installed skill registry.",
    "dependency_cycle": "Inspect the dependency graph before execution.",
    "TimeoutError": "Check backend latency and test a smaller supported workload.",
    "FileNotFoundError": "Check host-resolved inputs and required files.",
    "PermissionError": "Check existing file access without expanding grants.",
    "executor_not_connected": "Connect a reviewed executor before attempting the task.",
    "preflight_unavailable": "Inspect the runtime readiness check before attempting the task.",
}


def interval(events,total):
    if not total:
        return None
    z=1.959963984540054
    p=events/total
    d=1+z*z/total
    c=(p+z*z/(2*total))/d
    s=z*sqrt(p*(1-p)/total+z*z/(4*total*total))/d
    return [round(max(0,c-s),6),round(min(1,c+s),6)]


def anticipate(skill, preflight, history=None):
    """Current blockers outrank history. History never authorizes a task."""
    if not isinstance(preflight,dict) or type(preflight.get("ready")) is not bool:
        preflight={"ready":False,"blockers":["preflight_unavailable"]}
    ready=preflight["ready"]
    raw=preflight.get("blockers",[])
    if not isinstance(raw,(list,tuple)):
        raw=["preflight_unavailable"]
        ready=False
    codes=sorted({b if b in ("executor_not_connected","preflight_unavailable") else blocker_code(b)
                  for b in raw if isinstance(b,str)})
    if ready and codes:
        ready=False
    if not ready and not codes:
        codes=["preflight_unavailable"]
    history_ok=isinstance(history,dict) and not history.get("truncated") and not history.get("conflicting_attempts") and not history.get("ignored_records")
    row=next((r for r in history.get("skills",[]) if r.get("skill")==skill),None) if history_ok else None
    counts=row.get("recent_outcomes",{}) if row else {}
    n=sum(counts.get(k,0) for k in ("succeeded","failed","blocked"))
    problems=counts.get("failed",0)+counts.get("blocked",0)
    pending=counts.get("pending",0)
    issues=[]
    for issue in row.get("recurring_issues",[]) if row else []:
        code=issue.get("code")
        count=issue.get("count")
        if code in BLOCKERS|ERRORS|{"permission_missing","dependency_not_ready","other_error","other_blocker"} and type(count) is int and 2<=count<=problems:
            issues.append({"code":code,"count":count})
    issues.sort(key=lambda r:(-r["count"],r["code"]))
    checks=[{"source":"current_preflight","code":c,"action":CHECKS.get(c,"Inspect the reported prerequisite.")} for c in codes]
    checks.extend({"source":"historical_pattern","code":r["code"],"action":CHECKS.get(r["code"],"Reproduce the issue in a bounded regression test.")} for r in issues if r["code"] not in codes)
    if pending:
        checks.append({"source":"historical_pending","code":"pending_receipt","action":"Check the actual job status before resubmitting; historical pending receipts may be stale."})
    if not ready:
        state="currently_blocked"
    elif not history_ok or n<MIN_CLOSED:
        state="insufficient_history"
    elif issues:
        state="recurring_obstacles"
    else:
        state="no_recurring_obstacles_observed"
    return {"skill":skill,"state":state,"current_preflight_ready":ready,"current_blockers":codes,
            "history_available":history_ok,"history_window_days":30,"closed_attempts":n,
            "problem_attempts":problems,"historical_pending":pending,
            "historical_problem_fraction":round(problems/n,6) if n>=MIN_CLOSED else None,
            "historical_wilson_95":interval(problems,n) if n>=MIN_CLOSED else None,
            "recurring_issues":issues,"suggested_checks":checks[:12],
            "prediction_calibrated":False,"advisory_only":True,"execution_authorized":False}


def inspect_binding(session,skill,history=None):
    """Reuse the same target health set and binding permissions as execution."""
    binding=session.bindings.get(skill)
    if session.registry.get(skill) is None:
        preflight={"ready":False,"blockers":["skill_not_registered"]}
    elif binding is None:
        preflight={"ready":False,"blockers":["executor_not_connected"]}
    else:
        try:
            preflight=session.orchestrator.preflight_skill(skill,
                granted_permissions=set(binding.permissions),
                healthy_skills={skill} if binding.healthy() else set())
        except Exception:
            preflight={"ready":False,"blockers":["preflight_unavailable"]}
    return anticipate(skill,preflight,history)
