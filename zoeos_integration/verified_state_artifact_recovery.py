from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json

class VerifiedStateArtifactRecoveryError(ValueError):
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

class VerifiedStateArtifactRecovery:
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

    def load(self, state_artifact_path, *, expected_sha256, component_version):
        path = Path(state_artifact_path).expanduser().resolve()
        expected = str(expected_sha256 or "").strip().lower()
        reasons = []
        if path.name != self.FILE_NAME:
            reasons.append("state_artifact_name_mismatch")
        if len(expected) != 64 or any(ch not in "0123456789abcdef" for ch in expected):
            reasons.append("expected_sha256_required")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")
        if not path.is_file():
            reasons.append("state_artifact_missing")
        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise VerifiedStateArtifactRecoveryError("|".join(reasons))

        raw = path.read_bytes()
        actual = _sha256_bytes(raw)
        if actual != expected:
            raise VerifiedStateArtifactRecoveryError("state_artifact_checksum_mismatch")

        try:
            artifact = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise VerifiedStateArtifactRecoveryError("state_artifact_json_invalid") from exc

        reasons = []
        if artifact.get("schema_version") != 1:
            reasons.append("artifact_schema_version")
        if artifact.get("artifact_kind") != "zoeos_runtime_state":
            reasons.append("artifact_kind_mismatch")
        if artifact.get("atomic_replace_required") is not True:
            reasons.append("atomic_replace_contract_missing")
        if artifact.get("checksum_verification_required") is not True:
            reasons.append("checksum_contract_missing")
        if artifact.get("source_code_mutation_allowed") is not False:
            reasons.append("source_code_mutation_contract_invalid")
        if artifact.get("repository_action_allowed") is not False:
            reasons.append("repository_action_contract_invalid")

        state = dict(artifact.get("state") or {})
        reasons.extend(self.verify_state(state).reasons)
        source_fp = str(artifact.get("source_state_fingerprint") or "")
        if source_fp != str(state.get("state_fingerprint") or ""):
            reasons.append("source_state_fingerprint_mismatch")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise VerifiedStateArtifactRecoveryError("|".join(reasons))

        restored = json.loads(json.dumps(state))
        receipt = {
            "schema_version": 1,
            "component_version": str(component_version),
            "operation_kind": "verified_state_artifact_recovery",
            "state_artifact_name": self.FILE_NAME,
            "state_artifact_path": str(path),
            "artifact_sha256": actual,
            "restored_state_fingerprint": restored["state_fingerprint"],
            "checksum_verified": True,
            "json_parse_verified": True,
            "artifact_contract_verified": True,
            "state_fingerprint_verified": True,
            "recovery_performed": True,
            "file_mutation_performed": False,
            "repository_action_performed": False,
            "commands_executed": False,
            "staging_performed": False,
            "push_performed": False,
            "merge_performed": False,
            "promotion_performed": False,
        }
        receipt["recovery_receipt_fingerprint"] = _sha256_bytes(_canonical(receipt))
        return restored, receipt

    @staticmethod
    def verify_receipt(receipt):
        r = dict(receipt or {})
        reasons = []
        fp = str(r.get("recovery_receipt_fingerprint") or "")
        material = dict(r)
        material.pop("recovery_receipt_fingerprint", None)
        if r.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("recovery_receipt_fingerprint_missing")
        elif _sha256_bytes(_canonical(material)) != fp:
            reasons.append("recovery_receipt_fingerprint_mismatch")
        if len(str(r.get("artifact_sha256") or "")) != 64:
            reasons.append("artifact_sha256_required")
        if len(str(r.get("restored_state_fingerprint") or "")) != 64:
            reasons.append("restored_state_fingerprint_required")
        for key in ("checksum_verified","json_parse_verified","artifact_contract_verified",
                    "state_fingerprint_verified","recovery_performed"):
            if r.get(key) is not True:
                reasons.append(key + "_required")
        for key in ("file_mutation_performed","repository_action_performed","commands_executed",
                    "staging_performed","push_performed","merge_performed","promotion_performed"):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
