from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json
import os
import tempfile


class BoundedStateHistoryWriterError(ValueError):
    pass


@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self):
        return asdict(self)


def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class BoundedStateHistoryWriter:
    """
    Persist validated ZoeOS orchestration state as a numbered local history
    generation and atomically maintain a checksum index.

    Writes are restricted to a dedicated state-history directory. The writer
    never touches source code or Git state. Capacity is enforced fail-closed:
    when full, the caller must explicitly decide how to archive/prune history.
    """

    STATE_FILE = "zoeos_runtime_state.json"
    INDEX_FILE = "history_index.json"

    def __init__(self, *, max_generations=16):
        self.max_generations = int(max_generations)
        if self.max_generations < 2 or self.max_generations > 256:
            raise BoundedStateHistoryWriterError(
                "max_generations_must_be_between_2_and_256"
            )

    @staticmethod
    def verify_state(state):
        s = dict(state or {})
        reasons = []
        fp = str(s.get("state_fingerprint") or "")
        material = dict(s)
        material.pop("state_fingerprint", None)

        if s.get("schema_version") != 1:
            reasons.append("state_schema_version")
        if len(fp) != 64:
            reasons.append("state_fingerprint_missing")
        elif _sha256_bytes(_canonical(material)) != fp:
            reasons.append("state_fingerprint_mismatch")

        for key in ("stable_lineage", "failed_learning", "held_candidates"):
            if not isinstance(s.get(key), list):
                reasons.append(key + "_must_be_list")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))

    @staticmethod
    def _safe_root(path):
        root = Path(path).expanduser().resolve()
        if root.name in {"zoeos_integration", "tests", ".git"}:
            raise BoundedStateHistoryWriterError(
                "history_root_must_be_dedicated"
            )
        return root

    @staticmethod
    def _atomic_write(path: Path, raw: bytes):
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{path.name}.",
            suffix=".tmp",
            dir=str(path.parent),
        )
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    def _load_index(self, root: Path):
        path = root / self.INDEX_FILE
        if not path.exists():
            return {
                "schema_version": 1,
                "max_generations": self.max_generations,
                "generations": [],
            }

        try:
            index = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise BoundedStateHistoryWriterError(
                "history_index_json_invalid"
            ) from exc

        if index.get("schema_version") != 1:
            raise BoundedStateHistoryWriterError(
                "history_index_schema_invalid"
            )
        if int(index.get("max_generations") or 0) != self.max_generations:
            raise BoundedStateHistoryWriterError(
                "history_index_capacity_mismatch"
            )

        generations = list(index.get("generations") or [])
        seen = set()
        for item in generations:
            generation = int(item.get("generation") or 0)
            if generation <= 0:
                raise BoundedStateHistoryWriterError(
                    "history_index_generation_invalid"
                )
            if generation in seen:
                raise BoundedStateHistoryWriterError(
                    "history_index_duplicate_generation"
                )
            seen.add(generation)
            if len(str(item.get("sha256") or "")) != 64:
                raise BoundedStateHistoryWriterError(
                    "history_index_sha256_invalid"
                )
            if len(str(item.get("state_fingerprint") or "")) != 64:
                raise BoundedStateHistoryWriterError(
                    "history_index_state_fingerprint_invalid"
                )

        return index

    def write(
        self,
        state,
        history_root,
        *,
        generation,
        component_version,
    ):
        reasons = list(self.verify_state(state).reasons)
        generation = int(generation or 0)
        if generation <= 0:
            reasons.append("generation_required")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        root = self._safe_root(history_root)
        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise BoundedStateHistoryWriterError("|".join(reasons))

        root.mkdir(parents=True, exist_ok=True)
        index = self._load_index(root)
        generations = list(index["generations"])

        existing = {
            int(item["generation"]): item
            for item in generations
        }
        if generation in existing:
            raise BoundedStateHistoryWriterError(
                "generation_already_exists"
            )
        if len(generations) >= self.max_generations:
            raise BoundedStateHistoryWriterError(
                "history_capacity_reached"
            )
        if generations and generation <= max(
            int(item["generation"]) for item in generations
        ):
            raise BoundedStateHistoryWriterError(
                "generation_must_increase"
            )

        generation_dir = root / f"{generation:08d}"
        if generation_dir.exists():
            raise BoundedStateHistoryWriterError(
                "generation_directory_already_exists"
            )
        generation_dir.mkdir()

        artifact = {
            "schema_version": 1,
            "component_version": str(component_version),
            "artifact_kind": "zoeos_runtime_state",
            "generation": generation,
            "state": state,
            "source_state_fingerprint": state["state_fingerprint"],
            "atomic_replace_required": True,
            "checksum_verification_required": True,
            "source_code_mutation_allowed": False,
            "repository_action_allowed": False,
        }
        state_raw = (
            json.dumps(
                artifact,
                sort_keys=True,
                indent=2,
                ensure_ascii=False,
            )
            + "\n"
        ).encode("utf-8")
        state_sha = _sha256_bytes(state_raw)
        state_path = generation_dir / self.STATE_FILE
        self._atomic_write(state_path, state_raw)

        actual = _sha256_bytes(state_path.read_bytes())
        if actual != state_sha:
            raise BoundedStateHistoryWriterError(
                "state_post_write_checksum_mismatch"
            )

        generations.append({
            "generation": generation,
            "path": str(state_path.relative_to(root)),
            "sha256": state_sha,
            "state_fingerprint": state["state_fingerprint"],
        })
        generations.sort(key=lambda x: int(x["generation"]))

        new_index = {
            "schema_version": 1,
            "max_generations": self.max_generations,
            "generation_count": len(generations),
            "latest_generation": generation,
            "generations": generations,
            "source_code_mutation_allowed": False,
            "repository_action_allowed": False,
        }
        index_material = dict(new_index)
        new_index["index_fingerprint"] = _sha256_bytes(
            _canonical(index_material)
        )
        index_raw = (
            json.dumps(
                new_index,
                sort_keys=True,
                indent=2,
                ensure_ascii=False,
            )
            + "\n"
        ).encode("utf-8")
        index_path = root / self.INDEX_FILE
        self._atomic_write(index_path, index_raw)

        parsed_index = json.loads(index_path.read_text(encoding="utf-8"))
        if parsed_index != new_index:
            raise BoundedStateHistoryWriterError(
                "history_index_readback_mismatch"
            )

        receipt = {
            "schema_version": 1,
            "component_version": str(component_version),
            "operation_kind": "bounded_state_history_write",
            "generation": generation,
            "generation_count": len(generations),
            "state_path": str(state_path),
            "state_sha256": state_sha,
            "state_fingerprint": state["state_fingerprint"],
            "index_path": str(index_path),
            "index_sha256": _sha256_bytes(index_raw),
            "index_fingerprint": new_index["index_fingerprint"],
            "atomic_state_write_verified": True,
            "atomic_index_write_verified": True,
            "post_write_checksum_verified": True,
            "file_mutation_scope": "dedicated_state_history_only",
            "source_code_mutation_performed": False,
            "repository_action_performed": False,
            "git_command_executed": False,
            "staging_performed": False,
            "push_performed": False,
            "merge_performed": False,
            "promotion_performed": False,
        }
        receipt["history_write_receipt_fingerprint"] = _sha256_bytes(
            _canonical(receipt)
        )
        return receipt

    @staticmethod
    def verify_receipt(receipt):
        r = dict(receipt or {})
        reasons = []
        fp = str(r.get("history_write_receipt_fingerprint") or "")
        material = dict(r)
        material.pop("history_write_receipt_fingerprint", None)

        if r.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("history_write_receipt_fingerprint_missing")
        elif _sha256_bytes(_canonical(material)) != fp:
            reasons.append("history_write_receipt_fingerprint_mismatch")

        for key in (
            "state_sha256",
            "state_fingerprint",
            "index_sha256",
            "index_fingerprint",
        ):
            if len(str(r.get(key) or "")) != 64:
                reasons.append(key + "_required")

        for key in (
            "atomic_state_write_verified",
            "atomic_index_write_verified",
            "post_write_checksum_verified",
        ):
            if r.get(key) is not True:
                reasons.append(key + "_required")

        if r.get("file_mutation_scope") != "dedicated_state_history_only":
            reasons.append("file_mutation_scope_mismatch")

        for key in (
            "source_code_mutation_performed",
            "repository_action_performed",
            "git_command_executed",
            "staging_performed",
            "push_performed",
            "merge_performed",
            "promotion_performed",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
