"""Explicit snapshot selection; a supplied digest is not official attestation."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

from .checkpoint_integrity import inspect_snapshot, _hex
from .component_inventory import inspect_components, MAX_INDEX_BYTES
from .component_lock import build_component_lock


@dataclass(frozen=True)
class CheckpointSelection:
    cache_root: str
    model_id: str
    revision: str
    manifest_path: str
    manifest_sha256: str


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate manifest key")
        result[key] = value
    return result


def resolve_snapshot(selection: CheckpointSelection, model_id: str) -> tuple[Path, dict, dict]:
    """Check a complete snapshot without requiring a modular pipeline index."""
    if not isinstance(selection, CheckpointSelection) or selection.model_id != model_id:
        raise ValueError("Checkpoint model mismatch")
    if not _hex(selection.manifest_sha256, 64) or not _hex(selection.revision, 40):
        raise ValueError("Expected immutable revision and independent manifest digest")
    root = Path(selection.cache_root)
    manifest = Path(selection.manifest_path)
    if not root.is_absolute() or not manifest.is_absolute():
        raise ValueError("Expected absolute local paths")
    with manifest.open("rb") as stream:
        raw = stream.read(2_000_001)
    if len(raw) > 2_000_000 or hashlib.sha256(raw).hexdigest() != selection.manifest_sha256:
        raise ValueError("Manifest digest or size mismatch")
    data = json.loads(raw, object_pairs_hook=_unique_object)
    if (not isinstance(data, dict) or type(data.get("schema_version")) is not int
            or data["schema_version"] != 1 or data.get("model_id") != model_id
            or data.get("revision") != selection.revision or data.get("complete") is not True):
        raise ValueError("Manifest identity or completeness mismatch")
    expected = data.get("files")
    report = inspect_snapshot(root, model_id, selection.revision, expected)
    if report["status"] != "matched":
        raise ValueError("Checkpoint integrity: " + str(report["reason"]))
    snapshot = root.resolve(strict=True) / ("models--" + model_id.replace("/", "--")) / "snapshots" / selection.revision
    report["manifest_sha256"] = selection.manifest_sha256
    report["manifest_digest_matched"] = True
    return snapshot, report, expected


def resolve_checkpoint(selection: CheckpointSelection, model_id: str) -> tuple[Path, dict]:
    snapshot, report, expected = resolve_snapshot(selection, model_id)
    if "modular_model_index.json" not in expected:
        raise ValueError("Missing modular pipeline index")
    with (snapshot / "modular_model_index.json").open("rb") as stream:
        index_bytes = stream.read(MAX_INDEX_BYTES + 1)
    report["component_inventory"] = inspect_components(
        index_bytes, expected_sha256=expected["modular_model_index.json"],
        model_id=model_id, revision=selection.revision, files=expected,
    )
    report["component_lock"] = build_component_lock(report)
    return snapshot, report
