"""Persist Zoe's evidence-backed viewpoints with versioned JSON snapshots.

Storage is local, atomic and inspectable. No network access or execution.
"""
from __future__ import annotations

from pathlib import Path
import json
import os
import tempfile

from zoeos_integration.viewpoints import Evidence, Viewpoint


SCHEMA_VERSION = 1


def save_viewpoints(path: str | Path, viewpoints: dict[str, Viewpoint]) -> None:
    destination = Path(path)
    payload = {
        "schema_version": SCHEMA_VERSION,
        "viewpoints": {
            topic: {
                "evidence": [
                    {"source": e.source, "direction": e.direction,
                     "reliability": e.reliability, "summary": e.summary}
                    for e in view.evidence
                ]
            }
            for topic, view in sorted(viewpoints.items())
        },
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_path = tempfile.mkstemp(prefix=".zoe-viewpoints-", dir=destination.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, destination)
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


def load_viewpoints(path: str | Path) -> dict[str, Viewpoint]:
    source = Path(path)
    if not source.exists():
        return {}
    if source.stat().st_size > 2_000_000:
        raise ValueError("viewpoint snapshot exceeds size limit")
    payload = json.loads(source.read_text(encoding="utf-8"))
    if payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported viewpoint schema")
    raw = payload.get("viewpoints")
    if not isinstance(raw, dict) or len(raw) > 500:
        raise ValueError("invalid viewpoint collection")
    results = {}
    for topic, record in raw.items():
        if not isinstance(topic, str) or not isinstance(record, dict):
            raise ValueError("invalid viewpoint record")
        evidence = record.get("evidence")
        if not isinstance(evidence, list) or len(evidence) > 1000:
            raise ValueError("invalid viewpoint evidence")
        view = Viewpoint(topic)
        for entry in evidence:
            view.consider(Evidence(**entry))
        results[topic] = view
    return results
