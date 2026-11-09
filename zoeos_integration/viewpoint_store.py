"""Persistent, auditable viewpoint storage for ZoeOS.

Viewpoints represent revisable, evidence-based model preferences, not facts.
Atomic writes prevent truncated state; no external side effects.
"""
from __future__ import annotations

from pathlib import Path
import json
import os
import tempfile

from zoeos_integration.viewpoints import Evidence, Viewpoint


def load_viewpoints(path: str | Path) -> dict[str, Viewpoint]:
    path = Path(path)
    if not path.exists():
        return {}
    if path.stat().st_size > 2_000_000:
        raise ValueError("viewpoint store too large")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("schema_version") != 1 or not isinstance(raw.get("topics"), dict):
        raise ValueError("unsupported viewpoint store schema")
    views = {}
    for topic, items in raw["topics"].items():
        if not isinstance(topic, str) or not isinstance(items, list):
            raise ValueError("invalid topic evidence")
        view = Viewpoint(topic)
        for item in items:
            view.consider(Evidence(**item))
        views[topic] = view
    return views


def save_viewpoints(path: str | Path, views: dict[str, Viewpoint]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "topics": {
            topic: [
                {"source": e.source, "direction": e.direction,
                 "reliability": e.reliability, "summary": e.summary}
                for e in view.evidence
            ]
            for topic, view in sorted(views.items())
        },
    }
    descriptor, tmp = tempfile.mkstemp(dir=path.parent, prefix=".zoe-views-")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def add_evidence(path: str | Path, topic: str, item: Evidence) -> dict:
    if not topic.strip():
        raise ValueError("topic required")
    views = load_viewpoints(path)
    view = views.setdefault(topic, Viewpoint(topic))
    view.consider(item)
    save_viewpoints(path, views)
    return view.explain()
