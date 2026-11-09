"""Persist ZoeOS research plans as append-only, deduplicated history.

Local storage only. Atomic writes avoid partially-written history files.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import json
import os
import tempfile


def record_plan(history_path: str | Path, plan_json: str, *, recorded_at: str | None = None) -> dict:
    path = Path(history_path)
    plan = json.loads(plan_json)
    if not isinstance(plan, dict) or not isinstance(plan.get("experiments"), list):
        raise ValueError("invalid experiment plan")
    history = {"schema_version": 1, "experiments": {}}
    if path.exists():
        history = json.loads(path.read_text(encoding="utf-8"))
        if history.get("schema_version") != 1 or not isinstance(history.get("experiments"), dict):
            raise ValueError("invalid history schema")
    updated = 0
    timestamp = recorded_at or datetime.now(timezone.utc).isoformat()
    for experiment in plan["experiments"]:
        if not isinstance(experiment, dict):
            raise ValueError("experiment must be an object")
        key = experiment.get("finding_id")
        if not isinstance(key, str) or not key:
            raise ValueError("experiment requires finding_id")
        if key not in history["experiments"]:
            history["experiments"][key] = {"first_seen": timestamp, "proposal": experiment}
            updated += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(prefix=".zoe-research-", dir=path.parent, text=True)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(history, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
    return {"new_experiments": updated, "total_experiments": len(history["experiments"])}


def make_report(history_path: str | Path) -> str:
    history = json.loads(Path(history_path).read_text(encoding="utf-8"))
    experiments = history["experiments"]
    lines = ["# ZoeOS Research Progress", "", f"Tracked proposed experiments: {len(experiments)}", ""]
    for identifier, entry in sorted(experiments.items()):
        proposal = entry["proposal"]
        lines.append(f"- {proposal['title']} ({proposal['capability']}): {proposal['status']} — {proposal['source_url']}")
    return "\n".join(lines) + "\n"
