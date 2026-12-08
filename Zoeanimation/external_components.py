"""Resolve declared immutable external components against independent local manifests.

Advisory only: no loader overrides, licence approval or automatic revision selection.
"""
from __future__ import annotations

import hashlib
import json

from .checkpoint_selection import CheckpointSelection, resolve_checkpoint, resolve_snapshot
from .component_inventory import REQUIRED
from .checkpoint_integrity import _hex


def resolve_component_dependencies(primary: CheckpointSelection,
                                   external: dict[str, CheckpointSelection]) -> dict:
    snapshot, integrity = resolve_checkpoint(primary, primary.model_id)
    inventory = integrity["component_inventory"]
    report = {"scope": "declared_component_resolution", "status": "needs_validation",
              "components": [], "reasons": [], "lock_sha256": None,
              "runtime_loading_verified": False, "licence_verified": False,
              "generation_ready": False, "state_modified": False}
    reasons = report["reasons"]
    rows = inventory["components"]
    if (inventory["status"] == "blocked" or len(rows) != len(REQUIRED)
            or {r["name"] for r in rows} != REQUIRED):
        reasons.append("invalid_component_coverage")
        return report
    if not isinstance(external, dict) or set(external) - REQUIRED:
        raise ValueError("Unknown external component role")
    # Do not bypass the inventory's schema, subfolder or mutable-reference checks.
    allowed = {"external_component", "different_revision"}
    for reason in inventory["reasons"]:
        if reason.split(":", 1)[0] not in allowed:
            reasons.append(reason)
    if reasons:
        return report
    used = set()
    verified = {}
    for row in sorted(rows, key=lambda r: r["name"]):
        name, model, rev, subfolder = (row[k] for k in
                                      ("name", "repository", "declared_revision", "subfolder"))
        manifest_digest = primary.manifest_sha256
        if model == primary.model_id and rev == primary.revision:
            if name in external:
                reasons.append("unnecessary_override:" + name)
                continue
            if row["status"] != "declared_snapshot_match":
                reasons.append("unresolved_local_component:" + name)
                continue
        else:
            used.add(name)
            selected = external.get(name)
            if (not isinstance(selected, CheckpointSelection) or not _hex(rev, 40)
                    or selected.model_id != model or selected.revision != rev):
                reasons.append("external_selection_required:" + name)
                continue
            try:
                if selected not in verified:
                    verified[selected] = resolve_snapshot(selected, model)
                _, _, files = verified[selected]
            except (OSError, ValueError, RuntimeError):
                reasons.append("external_snapshot_unverified:" + name)
                continue
            if not any(path.startswith(subfolder + "/") for path in files):
                reasons.append("external_component_files_missing:" + name)
                continue
            manifest_digest = selected.manifest_sha256
        report["components"].append({"name": name, "model_id": model,
                                     "revision": rev, "subfolder": subfolder,
                                     "library": row["library"], "class_name": row["class_name"],
                                     "manifest_sha256": manifest_digest})
    for name in sorted(set(external) - used):
        if "unnecessary_override:" + name not in reasons:
            reasons.append("unused_external_selection:" + name)
    if not reasons and len(report["components"]) == len(REQUIRED):
        payload = {"schema_version": 1, "primary_manifest_sha256": primary.manifest_sha256,
                   "components": report["components"]}
        report["lock_sha256"] = hashlib.sha256(json.dumps(payload, sort_keys=True,
                                                          separators=(",", ":")).encode()).hexdigest()
        report["status"] = "declared_dependencies_resolved"
    return report
