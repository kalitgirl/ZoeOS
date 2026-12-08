"""Read-only review of declared modular pipeline components; no imports or loading."""
from __future__ import annotations

import hashlib
import json
import re

REQUIRED = frozenset({"image_encoder", "scheduler", "text_encoder", "tokenizer", "transformer", "vae"})
MAX_INDEX_BYTES = 2_000_000


def _hex(value, length):
    return isinstance(value, str) and re.fullmatch(f"[0-9a-f]{{{length}}}", value) is not None


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_index_key")
        result[key] = value
    return result


def inspect_components(raw: bytes, *, expected_sha256: str, model_id: str,
                       revision: str, files: dict) -> dict:
    """Inventory the declared six Wan roles, not dynamic runtime dependencies."""
    report = {"scope": "declared_modular_components_only", "status": "needs_validation",
              "components": [], "reasons": [], "component_dependencies_verified": False,
              "generation_ready": False}
    reasons = report["reasons"]
    try:
        if (not isinstance(raw, bytes) or len(raw) > MAX_INDEX_BYTES
                or not _hex(expected_sha256, 64) or hashlib.sha256(raw).hexdigest() != expected_sha256):
            raise ValueError("index_digest_mismatch")
        if not _hex(revision, 40) or not isinstance(files, dict):
            raise ValueError("invalid_snapshot_identity")
        index = json.loads(raw, object_pairs_hook=_pairs)
        if not isinstance(index, dict):
            raise ValueError("invalid_index")
        names = {key for key in index if not key.startswith("_")}
        for name in sorted(REQUIRED - names):
            reasons.append("missing_component:" + name)
        for name in sorted(names - REQUIRED):
            reasons.append("unexpected_component:" + name)
        for name in sorted(names & REQUIRED):
            spec = index[name]
            if (not isinstance(spec, list) or len(spec) != 3
                    or spec[0] not in ("diffusers", "transformers")
                    or not isinstance(spec[1], str) or not spec[1].isidentifier()
                    or not isinstance(spec[2], dict)):
                reasons.append("unsupported_component:" + name)
                continue
            config = spec[2]
            source = config.get("pretrained_model_name_or_path")
            rev = config.get("revision")
            subfolder = config.get("subfolder")
            row = {"name": name, "library": spec[0], "class_name": spec[1],
                   "repository": source if isinstance(source, str) else None,
                   "declared_revision": rev if isinstance(rev, str) else None,
                   "subfolder": subfolder if isinstance(subfolder, str) else None,
                   "status": "needs_validation"}
            report["components"].append(row)
            if (set(config) - {"pretrained_model_name_or_path", "revision", "subfolder", "type_hint", "variant"}
                    or config.get("type_hint", spec[:2]) != spec[:2]):
                reasons.append("unsupported_component_fields:" + name)
                continue
            if (not isinstance(subfolder, str) or not subfolder or "\\" in subfolder
                    or any(part in ("", ".", "..") for part in subfolder.split("/"))):
                reasons.append("unsafe_subfolder:" + name)
                continue
            if source != model_id:
                reasons.append(("external_component:" if isinstance(source, str) and re.fullmatch(
                    r"[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*", source) else
                    "unsupported_component_source:") + name)
                if not _hex(rev, 40):
                    reasons.append("unpinned_component:" + name)
                continue
            if rev != revision:
                reasons.append("unpinned_component:" + name if not _hex(rev, 40) else "different_revision:" + name)
                continue
            if not any(isinstance(path, str) and path.startswith(subfolder + "/") and _hex(digest, 64)
                       for path, digest in files.items()):
                reasons.append("component_files_missing:" + name)
                continue
            row["status"] = "declared_snapshot_match"
        report["status"] = "declared_references_matched" if not reasons else "needs_validation"
    except (ValueError, TypeError, RecursionError) as exc:
        reasons.append(str(exc)[:160])
        report["status"] = "blocked"
    return report
