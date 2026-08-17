from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json
import os
import tempfile

class AtomicStateArtifactPersistenceError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

class AtomicStateArtifactPersistence:
    FILE_NAME = "zoeos_runtime_state.json"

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
    def _safe_state_dir(path):
        root = Path(path).expanduser().resolve()
        if root.name in {"zoeos_integration", "tests", ".git"}:
            raise AtomicStateArtifactPersistenceError("state_directory_must_be_dedicated")
        return root

    def persist(self, state, state_directory, *, component_version):
        reasons = list(self.verify_state(state).reasons)
        if not str(component_version or "").strip():
            reasons.append("component_version_required")
        root = self._safe_state_dir(state_directory)
        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise AtomicStateArtifactPersistenceError("|".join(reasons))
        root.mkdir(parents=True, exist_ok=True)

        target = root / self.FILE_NAME
        payload = {
            "schema_version": 1,
            "component_version": str(component_version),
            "artifact_kind": "zoeos_runtime_state",
            "state": state,
            "source_state_fingerprint": state["state_fingerprint"],
            "atomic_replace_required": True,
            "checksum_verification_required": True,
            "source_code_mutation_allowed": False,
            "repository_action_allowed": False,
        }
        raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        expected_sha = _sha256_bytes(raw)

        fd, temp_name = tempfile.mkstemp(prefix=".zoeos_runtime_state.", suffix=".tmp", dir=str(root))
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, target)
            persisted = target.read_bytes()
            actual_sha = _sha256_bytes(persisted)
            if actual_sha != expected_sha:
                raise AtomicStateArtifactPersistenceError("post_write_checksum_mismatch")
            parsed = json.loads(persisted.decode("utf-8"))
            if parsed.get("source_state_fingerprint") != state["state_fingerprint"]:
                raise AtomicStateArtifactPersistenceError("persisted_state_fingerprint_mismatch")

            receipt = {
                "schema_version": 1,
                "component_version": str(component_version),
                "operation_kind": "atomic_state_artifact_persistence",
                "state_artifact_name": self.FILE_NAME,
                "state_artifact_path": str(target),
                "source_state_fingerprint": state["state_fingerprint"],
                "persisted_sha256": actual_sha,
                "atomic_replace_performed": True,
                "post_write_checksum_verified": True,
                "json_parse_verified": True,
                "source_code_mutation_performed": False,
                "repository_action_performed": False,
                "git_command_executed": False,
                "staging_performed": False,
                "push_performed": False,
                "merge_performed": False,
                "promotion_performed": False,
            }
            receipt["persistence_receipt_fingerprint"] = _sha256_bytes(_canonical(receipt))
            return receipt
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    @staticmethod
    def verify_receipt(receipt):
        r = dict(receipt or {})
        reasons = []
        fp = str(r.get("persistence_receipt_fingerprint") or "")
        material = dict(r)
        material.pop("persistence_receipt_fingerprint", None)
        if r.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("persistence_receipt_fingerprint_missing")
        elif _sha256_bytes(_canonical(material)) != fp:
            reasons.append("persistence_receipt_fingerprint_mismatch")
        if len(str(r.get("source_state_fingerprint") or "")) != 64:
            reasons.append("source_state_fingerprint_required")
        if len(str(r.get("persisted_sha256") or "")) != 64:
            reasons.append("persisted_sha256_required")
        for key in ("atomic_replace_performed", "post_write_checksum_verified", "json_parse_verified"):
            if r.get(key) is not True:
                reasons.append(key + "_required")
        for key in (
            "source_code_mutation_performed", "repository_action_performed", "git_command_executed",
            "staging_performed", "push_performed", "merge_performed", "promotion_performed",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
