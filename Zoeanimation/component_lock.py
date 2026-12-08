"""Conservative component lock planning for the checked primary snapshot.

External components and mutable references require independent resolution.
No dynamic imports, checkpoint mutation, loader calls or downloads.
"""
from __future__ import annotations

import hashlib
import json
import re

from .component_inventory import REQUIRED


def _hex(value, length):
    return isinstance(value, str) and re.fullmatch(f"[0-9a-f]{{{length}}}", value) is not None


def build_component_lock(integrity: dict) -> dict:
    """Bind declared component references to the checked manifest, not runtime use."""
    result = {"scope": "declared_component_lock", "status": "needs_validation",
              "components": [], "reasons": [], "lock_sha256": None,
              "component_dependencies_verified": False, "generation_ready": False}
    reasons = result["reasons"]
    if (integrity.get("status") != "matched" or integrity.get("bytes_match_expected") is not True
            or integrity.get("manifest_digest_matched") is not True
            or not _hex(integrity.get("manifest_sha256"), 64)
            or not _hex(integrity.get("revision"), 40)):
        reasons.append("snapshot_integrity_required")
        return result
    inventory = integrity.get("component_inventory")
    if not isinstance(inventory, dict) or inventory.get("status") != "declared_references_matched":
        reasons.append("unresolved_component_references")
        return result
    rows = inventory.get("components")
    if (not isinstance(rows, list) or len(rows) != len(REQUIRED)
            or any(not isinstance(row, dict) or not isinstance(row.get("name"), str) for row in rows)
            or {row["name"] for row in rows} != REQUIRED):
        reasons.append("invalid_component_coverage")
        return result
    for row in sorted(rows, key=lambda item: item["name"]):
        name = row["name"]
        if (row.get("status") != "declared_snapshot_match"
                or row.get("repository") != integrity.get("model_id")
                or row.get("declared_revision") != integrity["revision"]
                or row.get("library") not in ("diffusers", "transformers")
                or not isinstance(row.get("class_name"), str) or not row["class_name"].isidentifier()
                or not isinstance(row.get("subfolder"), str)
                or chr(92) in row["subfolder"]
                or any(part in ("", ".", "..") for part in row["subfolder"].split("/"))):
            reasons.append("invalid_component_lock:" + name)
            continue
        result["components"].append({
            "name": name, "model_id": row["repository"], "revision": row["declared_revision"],
            "subfolder": row["subfolder"], "library": row["library"], "class_name": row["class_name"],
            "manifest_sha256": integrity["manifest_sha256"],
        })
    if reasons:
        return result
    payload = {"schema_version": 1, "components": result["components"]}
    result["lock_sha256"] = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    result["status"] = "declared_references_locked"
    return result
