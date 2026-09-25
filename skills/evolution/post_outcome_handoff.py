from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Mapping

from .evolution_journal import EvolutionJournal
from .learning_snapshot import EvolutionLearningSnapshot
from .snapshot_bound_proposal import SnapshotBoundProposalPreparer
from .stable_outcome_recorder import OUTCOME_SCHEMA
from .stable_step_orchestrator import StableStepOrchestrator

SCHEMA = "zoeos.evolution-post-outcome-handoff.v1"
COMPONENT_VERSION = "0.1.0"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_AUTHORITY = {
    "may_edit_source": False, "may_execute_commands": False,
    "may_approve": False, "may_self_approve": False,
    "may_write_learning": False, "may_commit": False,
    "may_push": False, "may_merge": False,
    "may_deploy": False, "may_promote": False,
}


class PostOutcomeHandoffError(ValueError):
    pass


@dataclass(frozen=True)
class PostOutcomeHandoffVerification:
    ok: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise PostOutcomeHandoffError(reason)


class PostOutcomeHandoffCoordinator:
    """Turn one current verified stable outcome into the next advisory handoff."""

    def __init__(self, project_root: str | Path, journal: EvolutionJournal):
        self.project_root = Path(project_root).resolve()
        _require(self.project_root.is_dir(), "post_outcome_project_root_missing")
        _require(isinstance(journal, EvolutionJournal), "post_outcome_journal_required")
        self.journal = journal
        self.orchestrator = StableStepOrchestrator(self.project_root, journal=journal)
        self.preparer = SnapshotBoundProposalPreparer()

    @staticmethod
    def _copy(value: Any) -> Any:
        return json.loads(_canonical(value))

    def _verified_outcome(self, value: Mapping[str, Any]) -> dict[str, Any]:
        _require(isinstance(value, Mapping), "post_outcome_record_invalid")
        packet = self._copy(dict(value))
        _require(packet.get("schema") == OUTCOME_SCHEMA, "post_outcome_schema_invalid")
        claimed = packet.get("outcome_fingerprint_sha256")
        _require(isinstance(claimed, str) and _SHA256.fullmatch(claimed),
                 "post_outcome_fingerprint_invalid")
        unsigned = dict(packet)
        unsigned.pop("outcome_fingerprint_sha256", None)
        _require(_fingerprint(unsigned) == claimed, "post_outcome_fingerprint_mismatch")
        _require(packet.get("state") in {"recorded", "already_recorded"},
                 "post_outcome_state_invalid")
        outcome = packet.get("outcome")
        passed = packet.get("validation_passed")
        _require(outcome in {"success", "failure"} and type(passed) is bool,
                 "post_outcome_status_invalid")
        _require((outcome == "success") is passed, "post_outcome_status_mismatch")

        authority = packet.get("authority")
        _require(isinstance(authority, Mapping), "post_outcome_authority_invalid")
        for field, expected in _AUTHORITY.items():
            _require(authority.get(field) is expected,
                     "post_outcome_authority_escalation:" + field)
        _require(authority.get("bounded_verified_learning_write") is True,
                 "post_outcome_learning_provenance_missing")

        journal = self.journal.read_verified()
        _require(journal.get("journal_fingerprint") == packet.get("journal_fingerprint_sha256"),
                 "post_outcome_journal_stale")
        records = journal.get("records")
        _require(isinstance(records, list), "post_outcome_journal_invalid")
        record = next((r for r in records if isinstance(r, dict)
                       and r.get("record_fingerprint")
                       == packet.get("journal_record_fingerprint_sha256")), None)
        _require(record is not None, "post_outcome_journal_record_missing")
        pairs = (
            ("candidate_id", "candidate_id"),
            ("proposal_fingerprint_sha256", "proposal_fingerprint"),
            ("outcome", "outcome"),
            ("validation_passed", "validation_passed"),
            ("rollback_performed", "rollback_performed"),
        )
        for packet_field, record_field in pairs:
            _require(packet.get(packet_field) == record.get(record_field),
                     "post_outcome_journal_binding_mismatch:" + packet_field)
        evidence = record.get("evidence")
        _require(isinstance(evidence, Mapping)
                 and evidence.get("source") == "stable_validation_v1",
                 "post_outcome_evidence_invalid")
        evidence_pairs = (
            ("source_revision", "source_revision"),
            ("candidate_artifact_sha256", "candidate_artifact_sha256"),
            ("handoff_fingerprint_sha256", "handoff_fingerprint"),
            ("validation_evidence_fingerprint_sha256", "validation_evidence_fingerprint"),
            ("external_attestation_fingerprint_sha256", "external_attestation_fingerprint"),
        )
        for packet_field, evidence_field in evidence_pairs:
            _require(packet.get(packet_field) == evidence.get(evidence_field),
                     "post_outcome_evidence_binding_mismatch:" + packet_field)
        return packet

    def _fresh_state(self) -> tuple[dict[str, Any], dict[str, Any]]:
        snapshotter = EvolutionLearningSnapshot(self.journal)
        snapshot = snapshotter.capture()
        _require(snapshotter.verify_current(snapshot).ok,
                 "post_outcome_snapshot_not_current")
        handoff = self.orchestrator.prepare_next_step()
        _require(self.orchestrator.verify_current(handoff).ok,
                 "post_outcome_handoff_not_current")
        _require(handoff.get("learning", {}).get("snapshot") == snapshot,
                 "post_outcome_learning_binding_mismatch")
        return snapshot, handoff

    def prepare(self, outcome_record: Mapping[str, Any], *, observations: Any,
                candidates: Any, component_version: str, context: Any = None) -> dict[str, Any]:
        outcome = self._verified_outcome(outcome_record)
        snapshot, handoff = self._fresh_state()
        packet: dict[str, Any] = {
            "schema": SCHEMA,
            "component_version": COMPONENT_VERSION,
            "source_outcome_fingerprint_sha256": outcome["outcome_fingerprint_sha256"],
            "source_outcome": outcome["outcome"],
            "journal_fingerprint_sha256": snapshot["journal_fingerprint"],
            "learning_snapshot": snapshot,
            "stable_handoff": handoff,
            "authority": dict(_AUTHORITY),
        }

        if outcome["outcome"] == "failure":
            packet.update({
                "state": "review_required_after_failure",
                "next_action": "review_failure_before_preparing_another_candidate",
                "proposal_preparation": None,
            })
        else:
            proposal_context = {} if context is None else self._copy(context)
            _require(isinstance(proposal_context, dict), "post_outcome_context_invalid")
            for key in ("verified_outcome_fingerprint_sha256",
                        "verified_stable_handoff_fingerprint_sha256"):
                _require(key not in proposal_context, "post_outcome_reserved_context_key")
            proposal_context.update({
                "verified_outcome_fingerprint_sha256": outcome["outcome_fingerprint_sha256"],
                "verified_stable_handoff_fingerprint_sha256": handoff["handoff_fingerprint"],
                "evidence_source": "verified_stable_outcome_followup",
            })
            preparation = self.preparer.prepare(
                journal=self.journal, snapshot=snapshot, observations=observations,
                candidates=candidates, component_version=component_version,
                context=proposal_context,
            )
            _require(self.preparer.verify_current(preparation, self.journal).ok,
                     "post_outcome_proposal_not_current")
            packet.update({
                "state": "next_proposal_prepared",
                "next_action": "owner_review_required_before_any_execution",
                "proposal_preparation": preparation,
            })

        self._verified_outcome(outcome_record)
        _require(EvolutionLearningSnapshot(self.journal).verify_current(snapshot).ok,
                 "post_outcome_snapshot_became_stale")
        _require(self.orchestrator.verify_current(handoff).ok,
                 "post_outcome_handoff_became_stale")
        packet["handoff_fingerprint_sha256"] = _fingerprint(packet)
        _require(self.verify_current(packet, outcome_record).ok,
                 "post_outcome_self_verification_failed")
        return packet

    def verify_current(self, packet: Any,
                       outcome_record: Mapping[str, Any]) -> PostOutcomeHandoffVerification:
        reasons: list[str] = []
        if not isinstance(packet, Mapping):
            return PostOutcomeHandoffVerification(False, ("post_outcome_packet_invalid",))
        value = self._copy(dict(packet))
        claimed = value.get("handoff_fingerprint_sha256")
        unsigned = dict(value)
        unsigned.pop("handoff_fingerprint_sha256", None)
        if not isinstance(claimed, str) or not _SHA256.fullmatch(claimed) or _fingerprint(unsigned) != claimed:
            reasons.append("post_outcome_packet_fingerprint_mismatch")
        try:
            outcome = self._verified_outcome(outcome_record)
        except (PostOutcomeHandoffError, OSError, ValueError, TypeError) as exc:
            reasons.append(str(exc))
            outcome = None

        if value.get("schema") != SCHEMA or value.get("component_version") != COMPONENT_VERSION:
            reasons.append("post_outcome_packet_schema_invalid")
        if value.get("authority") != _AUTHORITY:
            reasons.append("post_outcome_packet_authority_invalid")
        snapshot = value.get("learning_snapshot")
        current_snapshot = EvolutionLearningSnapshot(self.journal).verify_current(snapshot)
        reasons.extend("snapshot:" + item for item in current_snapshot.reasons)
        handoff = value.get("stable_handoff")
        current_handoff = self.orchestrator.verify_current(handoff)
        reasons.extend("handoff:" + item for item in current_handoff.reasons)
        if isinstance(handoff, Mapping) and isinstance(snapshot, Mapping):
            if handoff.get("learning", {}).get("snapshot") != snapshot:
                reasons.append("post_outcome_packet_learning_binding_mismatch")
        if isinstance(snapshot, Mapping) and value.get("journal_fingerprint_sha256") != snapshot.get("journal_fingerprint"):
            reasons.append("post_outcome_packet_journal_binding_mismatch")

        if outcome is not None:
            if value.get("source_outcome_fingerprint_sha256") != outcome["outcome_fingerprint_sha256"]:
                reasons.append("post_outcome_packet_source_mismatch")
            preparation = value.get("proposal_preparation")
            if outcome["outcome"] == "failure":
                if value.get("state") != "review_required_after_failure" or preparation is not None:
                    reasons.append("post_outcome_failure_must_stop_for_review")
            else:
                if value.get("state") != "next_proposal_prepared" or not isinstance(preparation, Mapping):
                    reasons.append("post_outcome_success_proposal_missing")
                else:
                    verification = self.preparer.verify_current(preparation, self.journal)
                    reasons.extend("proposal:" + item for item in verification.reasons)
                    context = preparation.get("proposal", {}).get("context", {})
                    if context.get("verified_outcome_fingerprint_sha256") != outcome["outcome_fingerprint_sha256"]:
                        reasons.append("post_outcome_proposal_outcome_binding_mismatch")
                    if isinstance(handoff, Mapping) and context.get("verified_stable_handoff_fingerprint_sha256") != handoff.get("handoff_fingerprint"):
                        reasons.append("post_outcome_proposal_handoff_binding_mismatch")
        return PostOutcomeHandoffVerification(
            not reasons, tuple(dict.fromkeys(reasons))
        )
