from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any

from .evolution_journal import EvolutionJournal
from .learning_snapshot import EvolutionLearningSnapshot
from .safe_evolution_proposal_engine import fingerprint


SCHEMA = "zoeos.evolution-stable-step-handoff.v1"
SERIES_RE = re.compile(r"^v0\.94\.0-p([1-9][0-9]*)$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_VALIDATION_COMMANDS = 64
MAX_NEXT_STEP_CHARS = 4096


class StableStepOrchestratorError(ValueError):
    pass


@dataclass(frozen=True)
class StableStepVerification:
    ok: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise StableStepOrchestratorError(reason)


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_path(root: Path, relative: str) -> Path:
    _require(isinstance(relative, str) and relative, "stable_step_path_invalid")
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise StableStepOrchestratorError("stable_step_path_escapes_project") from exc
    return candidate


class StableStepOrchestrator:
    """Prepare the next maintenance handoff from verified local project state.

    The orchestrator is intentionally read-only. It verifies the newest stable
    maintenance artifact and its chain, fingerprints a bounded set of project
    control files, optionally attaches a current verified Evolution learning
    snapshot, and emits deterministic instructions for the next safe step.

    It never executes validation commands, edits source, performs repository
    actions, grants approval, or treats learning confidence as authority.
    """

    def __init__(self, project_root: str | Path, *, journal: EvolutionJournal | None = None):
        self.project_root = Path(project_root).resolve()
        _require(self.project_root.is_dir(), "stable_step_project_root_missing")
        if journal is not None and not isinstance(journal, EvolutionJournal):
            raise StableStepOrchestratorError("stable_step_journal_invalid")
        self.journal = journal

    def _release_candidates(self) -> list[tuple[int, Path]]:
        release_root = self.project_root / "releases"
        _require(release_root.is_dir(), "stable_step_release_root_missing")
        candidates: list[tuple[int, Path]] = []
        for child in release_root.iterdir():
            if not child.is_dir():
                continue
            match = SERIES_RE.fullmatch(child.name)
            if match is None:
                continue
            number = int(match.group(1))
            artifact = child / f"ZoeOS_{child.name}_stable_step.json"
            if artifact.is_file():
                candidates.append((number, artifact))
        _require(candidates, "stable_step_artifact_not_found")
        return sorted(candidates, key=lambda item: item[0])

    @staticmethod
    def _checksum_for(release_dir: Path, filename: str) -> str:
        checksum_file = release_dir / "SHA256SUMS.txt"
        _require(checksum_file.is_file(), "stable_step_checksum_file_missing")
        matches: list[str] = []
        try:
            lines = checksum_file.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            raise StableStepOrchestratorError("stable_step_checksum_file_unreadable") from exc
        for line in lines:
            parts = line.strip().split()
            if len(parts) == 2 and parts[1] == filename and SHA256_RE.fullmatch(parts[0]):
                matches.append(parts[0])
        _require(len(matches) == 1, "stable_step_checksum_entry_invalid")
        return matches[0]

    def _load_artifact(self, artifact_path: Path) -> tuple[dict[str, Any], str, bytes]:
        try:
            raw = artifact_path.read_bytes()
            artifact = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise StableStepOrchestratorError("stable_step_artifact_unreadable") from exc
        _require(isinstance(artifact, dict), "stable_step_artifact_must_be_object")
        supplied = self._checksum_for(artifact_path.parent, artifact_path.name)
        actual = _sha256_bytes(raw)
        _require(actual == supplied, "stable_step_artifact_checksum_mismatch")
        return artifact, actual, raw

    def _verify_artifact_contract(self, number: int, artifact_path: Path,
                                  artifact: dict[str, Any], digest: str) -> None:
        directory_version = f"v0.94.0-p{number}"
        artifact_version = f"0.94.0-p{number}"
        _require(artifact.get("schema") == "zoeos.stable-maintenance-step.v1",
                 "stable_step_schema_invalid")
        _require(artifact.get("version") == artifact_version,
                 "stable_step_version_mismatch")
        _require(artifact_path.parent.name == directory_version,
                 "stable_step_directory_version_mismatch")
        _require(artifact_path.name == f"ZoeOS_{directory_version}_stable_step.json",
                 "stable_step_filename_version_mismatch")
        _require(artifact.get("authority_added") is False,
                 "stable_step_authority_added")
        authority = artifact.get("authority")
        _require(isinstance(authority, dict) and authority,
                 "stable_step_authority_invalid")
        _require(all(value is False for value in authority.values()),
                 "stable_step_authority_escalation")

        required_validation = artifact.get("required_validation")
        _require(isinstance(required_validation, list) and required_validation
                 and len(required_validation) <= MAX_VALIDATION_COMMANDS,
                 "stable_step_validation_plan_invalid")
        _require(all(isinstance(item, str) and item.strip() for item in required_validation),
                 "stable_step_validation_plan_invalid")

        next_block = artifact.get("next_safe_step_preparation")
        _require(isinstance(next_block, dict), "stable_step_next_block_invalid")
        next_step = next_block.get("next")
        _require(isinstance(next_step, str) and next_step.strip()
                 and len(next_step) <= MAX_NEXT_STEP_CHARS,
                 "stable_step_next_instruction_invalid")
        _require(next_block.get("promotion_authority") is False,
                 "stable_step_promotion_authority_invalid")

        if number > 1:
            base = artifact.get("stable_base")
            _require(isinstance(base, dict) and base.get("immutable") is True,
                     "stable_step_base_invalid")
            base_directory_version = f"v0.94.0-p{number - 1}"
            base_artifact_version = f"0.94.0-p{number - 1}"
            expected_base_path = (
                f"releases/{base_directory_version}/"
                f"ZoeOS_{base_directory_version}_stable_step.json"
            )
            _require(base.get("version") == base_artifact_version,
                     "stable_step_base_version_invalid")
            _require(base.get("artifact") == expected_base_path,
                     "stable_step_base_path_invalid")
            base_digest = base.get("artifact_sha256")
            _require(isinstance(base_digest, str) and SHA256_RE.fullmatch(base_digest),
                     "stable_step_base_checksum_invalid")
            base_path = _canonical_path(self.project_root, expected_base_path)
            _require(base_path.is_file(), "stable_step_base_artifact_missing")
            try:
                actual_base_digest = _sha256_bytes(base_path.read_bytes())
            except OSError as exc:
                raise StableStepOrchestratorError("stable_step_base_artifact_unreadable") from exc
            _require(actual_base_digest == base_digest,
                     "stable_step_base_checksum_mismatch")

        _require(SHA256_RE.fullmatch(digest) is not None,
                 "stable_step_artifact_digest_invalid")

    def _control_state(self, latest_artifact: Path) -> dict[str, Any]:
        relative_paths = [
            "ZOEOS_SYSTEM_MANIFEST.json",
            "skills/evolution/manifest.json",
            latest_artifact.relative_to(self.project_root).as_posix(),
            (latest_artifact.parent / "SHA256SUMS.txt").relative_to(self.project_root).as_posix(),
            (latest_artifact.parent / "CHANGELOG.txt").relative_to(self.project_root).as_posix(),
        ]
        files: list[dict[str, Any]] = []
        for relative in relative_paths:
            path = _canonical_path(self.project_root, relative)
            _require(path.is_file(), "stable_step_control_file_missing")
            try:
                raw = path.read_bytes()
            except OSError as exc:
                raise StableStepOrchestratorError("stable_step_control_file_unreadable") from exc
            files.append({
                "path": relative,
                "sha256": _sha256_bytes(raw),
                "size_bytes": len(raw),
            })
        files.sort(key=lambda row: row["path"])
        return {
            "files": files,
            "state_fingerprint": fingerprint(files),
        }

    def inspect_latest(self) -> dict[str, Any]:
        number, artifact_path = self._release_candidates()[-1]
        artifact, digest, _ = self._load_artifact(artifact_path)
        self._verify_artifact_contract(number, artifact_path, artifact, digest)
        return {
            "version": artifact["version"],
            "release_number": number,
            "artifact": artifact_path.relative_to(self.project_root).as_posix(),
            "artifact_sha256": digest,
            "repository": artifact.get("repository"),
            "required_validation": deepcopy(artifact["required_validation"]),
            "next_instruction": artifact["next_safe_step_preparation"]["next"],
            "control_state": self._control_state(artifact_path),
            "authority": {
                "may_edit_source": False,
                "may_execute_commands": False,
                "may_write_learning": False,
                "may_commit": False,
                "may_push": False,
                "may_merge": False,
                "may_deploy": False,
                "may_promote": False,
            },
        }

    def _learning_state(self) -> dict[str, Any]:
        if self.journal is None:
            return {
                "available": False,
                "reason": "journal_not_supplied",
                "advisory_only": True,
            }
        snapshotter = EvolutionLearningSnapshot(self.journal)
        snapshot = snapshotter.capture()
        verification = snapshotter.verify_current(snapshot)
        _require(verification.ok, "stable_step_learning_snapshot_not_current")
        return {
            "available": True,
            "advisory_only": True,
            "snapshot": snapshot,
        }

    def prepare_next_step(self) -> dict[str, Any]:
        stable = self.inspect_latest()
        packet: dict[str, Any] = {
            "schema": SCHEMA,
            "state": "prepared_read_only",
            "stable": stable,
            "learning": self._learning_state(),
            "next_step": {
                "instruction": stable["next_instruction"],
                "required_validation": deepcopy(stable["required_validation"]),
                "validation_executed": False,
            },
            "rules": [
                "Re-read and verify the newest stable artifact before preparing work.",
                "Treat verified learning as advisory evidence, never as execution authority.",
                "Do not claim a validation command ran unless an execution receipt proves it.",
                "Keep edits bounded to the declared next step and preserve unrelated functionality.",
                "Fail closed if stable lineage, checksums, control-state fingerprints, or learning integrity drift.",
                "Require a new versioned artifact, checksum and changelog only after the step passes its tests.",
            ],
            "authority": {
                "may_edit_source": False,
                "may_execute_commands": False,
                "may_approve": False,
                "may_write_learning": False,
                "may_commit": False,
                "may_push": False,
                "may_merge": False,
                "may_deploy": False,
                "may_promote": False,
            },
        }
        packet["handoff_fingerprint"] = fingerprint(packet)
        return packet

    def verify_current(self, packet: Any) -> StableStepVerification:
        if not isinstance(packet, dict):
            return StableStepVerification(False, ("stable_step_packet_must_be_object",))

        reasons: list[str] = []
        supplied_fingerprint = packet.get("handoff_fingerprint")
        unsigned = deepcopy(packet)
        unsigned.pop("handoff_fingerprint", None)
        try:
            recomputed_fingerprint = fingerprint(unsigned)
        except (TypeError, ValueError, RecursionError):
            recomputed_fingerprint = None
        if not isinstance(supplied_fingerprint, str) or supplied_fingerprint != recomputed_fingerprint:
            reasons.append("stable_step_handoff_fingerprint_mismatch")

        try:
            expected = self.prepare_next_step()
        except (StableStepOrchestratorError, OSError, ValueError, TypeError, RecursionError) as exc:
            reasons.append(str(exc) or exc.__class__.__name__)
            return StableStepVerification(False, tuple(dict.fromkeys(reasons)))

        if packet != expected:
            reasons.insert(0, "stable_step_packet_not_current")
            if (
                supplied_fingerprint == recomputed_fingerprint
                and supplied_fingerprint != expected.get("handoff_fingerprint")
            ):
                reasons.append("stable_step_handoff_fingerprint_stale")

        return StableStepVerification(not reasons, tuple(dict.fromkeys(reasons)))
