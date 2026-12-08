"""Derive bounded advisory experience from host execution receipts."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import re

DAY = 86400
WINDOW = 180 * DAY
RECENT = 30 * DAY
MAX_RECORDS = 20000
ID = re.compile(r"exec_[a-f0-9]{32}")
SKILL = re.compile(r"[a-zA-Z0-9_.-]{1,64}")
BLOCKERS = {"skill_not_registered","dependency_cycle","skill_disabled",
            "internet_unavailable","health_check_not_passing"}
ERRORS = {"ValueError","RuntimeError","TimeoutError","OSError","FileNotFoundError",
          "PermissionError","SkillExecutionError"}


def timestamp(value):
    if not isinstance(value,str):
        raise ValueError("invalid_timestamp")
    date = datetime.fromisoformat(value.replace("Z","+00:00"))
    if date.tzinfo is None:
        raise ValueError("invalid_timestamp")
    return date.timestamp()


def status(row):
    state=row.get("status")
    if not isinstance(state,str):
        return None
    ready,started,success=(row.get(k) for k in ("preflight_ready","started","succeeded"))
    if any(type(v) is not bool for v in (ready,started,success)):
        return None
    if state=="succeeded" and ready and started and success and not row.get("error_class") and not row.get("blockers"):
        return state
    if state=="blocked" and not ready and not started and not success:
        return state
    if state in {"failed","pending"} and ready and started and not success:
        return state
    return None


def blocker_code(raw):
    if not isinstance(raw,str):
        return "other_blocker"
    if raw in BLOCKERS:
        return raw
    if raw.startswith("permission_missing:"):
        return "permission_missing"
    if raw.startswith("dependency_not_ready:"):
        return "dependency_not_ready"
    return "other_blocker"


def summarize(records, allowed_skills, *, now=None):
    """Only closed, consistent outcomes inform lessons; no arbitrary error text."""
    if now is None:
        now=datetime.now(timezone.utc).timestamp()
    allowed={s for s in allowed_skills if isinstance(s,str) and SKILL.fullmatch(s)}
    attempts={}
    conflicts=set()
    ignored=0
    for row in records[-MAX_RECORDS:]:
        if not isinstance(row,dict):
            ignored+=1
            continue
        execution=row.get("execution_id")
        skill=row.get("skill_id")
        outcome=status(row)
        if not isinstance(execution,str) or not ID.fullmatch(execution) or not isinstance(skill,str) or skill not in allowed or not outcome:
            ignored+=1
            continue
        try:
            completed=timestamp(row.get("completed_at"))
            created=timestamp(row.get("created_at"))
        except (ValueError,OverflowError,OSError):
            ignored+=1
            continue
        if not created<=completed<=now+5 or completed<now-WINDOW:
            ignored+=1
            continue
        blockers=row.get("blockers")
        codes=tuple(sorted({blocker_code(b) for b in blockers})) if isinstance(blockers,(tuple,list)) and outcome=="blocked" else ()
        error=row.get("error_class")
        error=error if isinstance(error,str) and error in ERRORS else "other_error"
        item=(skill,outcome,completed,codes,error if outcome=="failed" else None)
        old=attempts.get(execution)
        if old is None:
            attempts[execution]=item
        elif old==item:
            continue
        elif old[0]==skill and old[1]=="pending" and outcome!="pending" and completed>=old[2]:
            attempts[execution]=item
        else:
            conflicts.add(execution)
    by_skill=defaultdict(Counter)
    issues=defaultdict(Counter)
    recent=defaultdict(Counter)
    latest={}
    for execution,(skill,outcome,completed,codes,error) in attempts.items():
        if execution in conflicts:
            continue
        by_skill[skill][outcome]+=1
        if completed>=now-RECENT:
            recent[skill][outcome]+=1
            for code in codes:
                issues[skill][code]+=1
            if error:
                issues[skill][error]+=1
        if skill not in latest or completed>latest[skill][0]:
            latest[skill]=(completed,outcome)
    skills=[]
    for skill,counts in sorted(by_skill.items()):
        skills.append({"skill":skill,"outcomes":dict(counts),"recent_outcomes":dict(recent[skill]),
                       "latest_reported_status":latest[skill][1],
                       "recurring_issues":[{"code":code,"count":count} for code,count in sorted(issues[skill].items()) if count>=2]})
    return {"advisory_only":True,"window_days":180,"recent_days":30,
            "skills":skills,"ignored_records":ignored,"conflicting_attempts":len(conflicts),
            "truncated":len(records)>MAX_RECORDS}


def hints(report, limit=12):
    """Fixed host phrasing only, not user/executor text or permission grants."""
    result=[]
    for row in report["skills"]:
        skill=row["skill"]
        counts=row["recent_outcomes"]
        for issue in row["recurring_issues"]:
            result.append({"kind":"recent_recurring_issue","key":skill+"/"+issue["code"],
                           "count":issue["count"],"advisory_only":True})
        if counts.get("succeeded",0)>=2:
            result.append({"kind":"recent_reported_success","key":skill,
                           "count":counts["succeeded"],"advisory_only":True})
    return sorted(result,key=lambda r:(r["kind"]!="recent_recurring_issue",-r["count"],r["key"]))[:limit]
