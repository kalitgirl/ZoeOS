"""Owner-managed persistent objectives; prioritisation never executes work."""
from copy import deepcopy
import re
import math

MAX_GOALS = 64
IDENTIFIER = re.compile(r"[a-z][a-z0-9_-]{0,31}")
STATES = {"open", "owner_completed", "owner_cancelled"}
HELP = ("/goal add ID PRIORITY DEPENDENCIES TITLE (use - for no dependencies); "
        "/goal list; /goal next; /goal priority ID 1-5; "
        "/goal done ID CONFIRM; /goal cancel ID CONFIRM; /goal remove ID CONFIRM")


def validate(goals):
    if not isinstance(goals, dict) or len(goals) > MAX_GOALS:
        raise ValueError("invalid_goal_store")
    for key, row in goals.items():
        if (not isinstance(key, str) or not IDENTIFIER.fullmatch(key) or not isinstance(row, dict)
                or set(row) != {"title", "priority", "dependencies", "status", "created"}
                or not isinstance(row["title"], str) or not 1 <= len(row["title"]) <= 240
                or type(row["priority"]) is not int or not 1 <= row["priority"] <= 5
                or not isinstance(row["status"], str) or row["status"] not in STATES
                or type(row["created"]) not in (int, float) or not math.isfinite(row["created"])):
            raise ValueError("invalid_goal_record")
        deps = row["dependencies"]
        if (not isinstance(deps, list) or len(deps) > 8 or any(not isinstance(d,str) or d not in goals for d in deps)
                or len(set(deps)) != len(deps) or key in deps):
            raise ValueError("invalid_goal_dependencies")
    # Bounded DAG traversal, caching validated subgraphs.
    checked=set()
    def check(key, stack):
        if key in stack:
            raise ValueError("goal_dependency_cycle")
        if key not in checked:
            for d in goals[key]["dependencies"]:
                check(d, stack | {key})
            checked.add(key)
    for key in goals:
        check(key,set())
        if goals[key]["status"] == "owner_completed" and any(goals[d]["status"] != "owner_completed" for d in goals[key]["dependencies"]):
            raise ValueError("completed_goal_has_unfinished_dependency")


def report(goals):
    validate(goals)
    rows=[]
    for key,row in goals.items():
        waiting=[d for d in row["dependencies"] if goals[d]["status"]!="owner_completed"]
        state=row["status"] if row["status"]!="open" else "waiting" if waiting else "ready_for_review"
        rows.append({"id":key,**deepcopy(row),"state":state,"waiting_for":waiting})
    rows.sort(key=lambda r:(-r["priority"],r["created"],r["id"]))
    return {"goals":rows,"next":[r["id"] for r in rows if r["state"]=="ready_for_review"][:5],
            "completed":sum(r["status"]=="owner_completed" for r in rows),
            "total":len(rows),"execution_authorized":False}


def command(goals, text, now, safe_title):
    """Return new state and local response; caller owns authorization/persistence."""
    validate(goals)
    result=deepcopy(goals)
    parts=text.split(maxsplit=2)
    action=parts[1].lower() if len(parts)>1 else "list"
    arg=parts[2] if len(parts)>2 else ""
    if action in {"list","next"} and not arg:
        view=report(result)
        rows=view["goals"] if action=="list" else [r for r in view["goals"] if r["id"] in view["next"]]
        lines=[f"{r['id']} [P{r['priority']}, {r['state']}] {r['title']}" + ("; waiting for "+", ".join(r['waiting_for']) if r['waiting_for'] else "") for r in rows]
        return result,"\n".join(lines) or "No matching objectives.",view
    if action=="add":
        fields=arg.split(maxsplit=3)
        if len(fields)!=4:
            raise ValueError("goal_add_requires_id_priority_dependencies_title")
        key,priority,deps,title=fields
        if not IDENTIFIER.fullmatch(key) or key in result or len(result)>=MAX_GOALS:
            raise ValueError("goal_id_invalid_duplicate_or_capacity")
        if priority not in {"1","2","3","4","5"} or not safe_title(title) or len(title)>240:
            raise ValueError("invalid_goal_priority_or_title")
        dependencies=[] if deps=="-" else deps.split(",")
        result[key]={"title":title,"priority":int(priority),"dependencies":dependencies,"status":"open","created":now}
        message=f"Objective {key} recorded. No task executed."
    elif action in {"priority","done","cancel","remove"}:
        fields=arg.split()
        if len(fields)!=2 or fields[0] not in result:
            raise ValueError("unknown_goal_or_invalid_arguments")
        key,value=fields
        row=result[key]
        if action=="priority":
            if value not in {"1","2","3","4","5"} or row["status"]!="open":
                raise ValueError("invalid_priority_or_closed_goal")
            row["priority"]=int(value)
            message=f"Objective {key} priority updated."
        else:
            if value!="CONFIRM":
                raise ValueError("explicit_confirmation_required")
            if action=="remove":
                if any(key in r["dependencies"] for r in result.values()):
                    raise ValueError("goal_still_required_by_dependants")
                del result[key]
                message=f"Objective {key} removed."
            else:
                if row["status"]!="open":
                    raise ValueError("goal_already_closed")
                if action=="done" and any(result[d]["status"]!="owner_completed" for d in row["dependencies"]):
                    raise ValueError("goal_dependencies_unfinished")
                row["status"]="owner_completed" if action=="done" else "owner_cancelled"
                message=f"Objective {key} marked {row['status']} by owner; not independently verified."
    else:
        return result,HELP,report(result)
    validate(result)
    return result,message,report(result)
