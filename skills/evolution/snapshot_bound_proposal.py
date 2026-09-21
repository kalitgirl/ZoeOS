"""Prepare Evolution proposals only from a current verified learning snapshot.

This module is deliberately advisory. It does not write state, execute commands, edit
source, perform repository actions, persist memory, merge, deploy, or promote releases.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import re
from typing import Any

from .evolution_journal import EvolutionJournal
from .learning_snapshot import EvolutionLearningSnapshot
from .safe_evolution_proposal_engine import (
    SafeEvolutionProposalEngine,
    candidate as normalize_candidate,
)


class SnapshotBoundProposalError(ValueError):
    pass


@dataclass(frozen=True)
class SnapshotBoundProposalVerification:
    ok: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise SnapshotBoundProposalError("invalid_json_value") from exc


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_RESERVED_CONTEXT_KEYS = frozenset({
    "verified_learning_snapshot_fingerprint",
    "verified_learning_journal_fingerprint",
})
_AUTHORITY_FALSE_FIELDS = (
    "source_modification_allowed",
    "repository_actions_allowed",
    "execution_authority_granted",
    "memory_persistence_allowed",
)


class SnapshotBoundProposalPreparer:
    """Bind proposal ranking to one exact, current, verified Evolution snapshot."""

    SCHEMA_VERSION = 1
    RECORD_KIND = "zoeos_snapshot_bound_evolution_proposal_preparation"

    @staticmethod
    def _copy(value: Any) -> Any:
        return json.loads(_canonical(value))

    @classmethod
    def _normalized_candidates(cls, candidates: Any) -> list[dict[str, Any]]:
        if not isinstance(candidates, list) or not 1 <= len(candidates) <= 64:
            raise SnapshotBoundProposalError("candidate_set_required_or_too_large")
        try:
            rows = [normalize_candidate(row) for row in cls._copy(candidates)]
        except (TypeError, ValueError) as exc:
            raise SnapshotBoundProposalError("candidate_invalid:" + str(exc)) from exc
        if len({row["candidate_id"] for row in rows}) != len(rows):
            raise SnapshotBoundProposalError("duplicate_candidate_id")
        rows.sort(key=lambda row: row["candidate_id"])
        return rows

    @classmethod
    def _bind_candidates(
        cls,
        candidates: list[dict[str, Any]],
        snapshot: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], dict[str, dict[str, float]]]:
        confidence = snapshot.get("candidate_confidence")
        if not isinstance(confidence, dict):
            raise SnapshotBoundProposalError("snapshot_candidate_confidence_invalid")
        bound: list[dict[str, Any]] = []
        bindings: dict[str, dict[str, float]] = {}
        for row in candidates:
            updated = dict(row)
            candidate_id = row["candidate_id"]
            if candidate_id in confidence:
                input_confidence = float(row["confidence"])
                learned_confidence = float(confidence[candidate_id])
                updated["confidence"] = learned_confidence
                bindings[candidate_id] = {
                    "input_confidence": input_confidence,
                    "verified_snapshot_confidence": learned_confidence,
                }
            bound.append(updated)
        return bound, dict(sorted(bindings.items()))

    @classmethod
    def _context(
        cls,
        context: Any,
        snapshot_fingerprint: str,
        journal_fingerprint: str,
    ) -> dict[str, Any]:
        if context is None:
            value: dict[str, Any] = {}
        else:
            copied = cls._copy(context)
            if not isinstance(copied, dict):
                raise SnapshotBoundProposalError("context_must_be_object")
            value = copied
        if _RESERVED_CONTEXT_KEYS.intersection(value):
            raise SnapshotBoundProposalError("reserved_learning_context_key")
        value["verified_learning_snapshot_fingerprint"] = snapshot_fingerprint
        value["verified_learning_journal_fingerprint"] = journal_fingerprint
        return value

    def prepare(
        self,
        *,
        journal: EvolutionJournal,
        snapshot: Any,
        observations: Any,
        candidates: Any,
        component_version: str,
        context: Any = None,
    ) -> dict[str, Any]:
        if not isinstance(journal, EvolutionJournal):
            raise SnapshotBoundProposalError("evolution_journal_required")
        snapshot_copy = self._copy(snapshot)
        if not isinstance(snapshot_copy, dict):
            raise SnapshotBoundProposalError("learning_snapshot_must_be_object")

        freshness = EvolutionLearningSnapshot(journal).verify_current(snapshot_copy)
        if not freshness.ok:
            detail = "|".join(freshness.reasons)
            raise SnapshotBoundProposalError("learning_snapshot_not_current:" + detail)

        snapshot_fingerprint = snapshot_copy.get("snapshot_fingerprint")
        journal_fingerprint = snapshot_copy.get("journal_fingerprint")
        if not isinstance(snapshot_fingerprint, str) or not _SHA256_RE.fullmatch(snapshot_fingerprint):
            raise SnapshotBoundProposalError("snapshot_fingerprint_invalid")
        if not isinstance(journal_fingerprint, str) or not _SHA256_RE.fullmatch(journal_fingerprint):
            raise SnapshotBoundProposalError("journal_fingerprint_invalid")

        unbound = self._normalized_candidates(candidates)
        bound, bindings = self._bind_candidates(unbound, snapshot_copy)
        proposal_context = self._context(
            context,
            snapshot_fingerprint,
            journal_fingerprint,
        )
        try:
            proposal = SafeEvolutionProposalEngine().propose(
                observations,
                bound,
                component_version=component_version,
                learned_outcomes=[],
                context=proposal_context,
            )
        except (TypeError, ValueError) as exc:
            raise SnapshotBoundProposalError("proposal_preparation_failed:" + str(exc)) from exc

        unsigned = {
            "schema_version": self.SCHEMA_VERSION,
            "record_kind": self.RECORD_KIND,
            "learning_snapshot": snapshot_copy,
            "learning_snapshot_fingerprint": snapshot_fingerprint,
            "journal_fingerprint": journal_fingerprint,
            "candidate_inputs_unbound": unbound,
            "learning_bindings": bindings,
            "proposal": proposal,
            "advisory_only": True,
            "source_modification_allowed": False,
            "repository_actions_allowed": False,
            "execution_authority_granted": False,
            "memory_persistence_allowed": False,
        }
        result = dict(unsigned)
        result["preparation_fingerprint"] = _fingerprint(unsigned)
        return result

    @classmethod
    def verify(cls, preparation: Any) -> SnapshotBoundProposalVerification:
        reasons: list[str] = []
        if not isinstance(preparation, dict):
            return SnapshotBoundProposalVerification(False, ("preparation_must_be_object",))
        try:
            value = cls._copy(preparation)
        except SnapshotBoundProposalError as exc:
            return SnapshotBoundProposalVerification(False, (str(exc),))

        expected_keys = {
            "schema_version",
            "record_kind",
            "learning_snapshot",
            "learning_snapshot_fingerprint",
            "journal_fingerprint",
            "candidate_inputs_unbound",
            "learning_bindings",
            "proposal",
            "advisory_only",
            "source_modification_allowed",
            "repository_actions_allowed",
            "execution_authority_granted",
            "memory_persistence_allowed",
            "preparation_fingerprint",
        }
        if set(value) != expected_keys:
            reasons.append("preparation_shape_invalid")
        if value.get("schema_version") != cls.SCHEMA_VERSION:
            reasons.append("schema_version")
        if value.get("record_kind") != cls.RECORD_KIND:
            reasons.append("record_kind")
        if value.get("advisory_only") is not True:
            reasons.append("advisory_only_required")
        for field in _AUTHORITY_FALSE_FIELDS:
            if value.get(field) is not False:
                reasons.append(field + "_must_be_false")

        supplied = value.get("preparation_fingerprint")
        if not isinstance(supplied, str) or not _SHA256_RE.fullmatch(supplied):
            reasons.append("preparation_fingerprint_invalid")
        else:
            unsigned = dict(value)
            unsigned.pop("preparation_fingerprint", None)
            try:
                if _fingerprint(unsigned) != supplied:
                    reasons.append("preparation_fingerprint_mismatch")
            except SnapshotBoundProposalError:
                reasons.append("preparation_not_canonical_json")

        snapshot = value.get("learning_snapshot")
        snapshot_verification = EvolutionLearningSnapshot.verify(snapshot)
        if not snapshot_verification.ok:
            reasons.extend("learning_snapshot:" + item for item in snapshot_verification.reasons)

        if isinstance(snapshot, dict):
            if value.get("learning_snapshot_fingerprint") != snapshot.get("snapshot_fingerprint"):
                reasons.append("learning_snapshot_fingerprint_mismatch")
            if value.get("journal_fingerprint") != snapshot.get("journal_fingerprint"):
                reasons.append("journal_fingerprint_mismatch")

        proposal = value.get("proposal")
        proposal_verification = SafeEvolutionProposalEngine.verify(proposal)
        if not proposal_verification.ok:
            reasons.extend("proposal:" + item for item in proposal_verification.reasons)

        try:
            unbound = cls._normalized_candidates(value.get("candidate_inputs_unbound"))
            if not isinstance(snapshot, dict):
                raise SnapshotBoundProposalError("learning_snapshot_must_be_object")
            bound, bindings = cls._bind_candidates(unbound, snapshot)
            if value.get("learning_bindings") != bindings:
                reasons.append("learning_bindings_mismatch")
            if not isinstance(proposal, dict):
                raise SnapshotBoundProposalError("proposal_must_be_object")
            if proposal.get("candidate_inputs") != bound:
                reasons.append("bound_candidate_inputs_mismatch")
            if proposal.get("learned_outcomes") != []:
                reasons.append("raw_learned_outcomes_forbidden")

            context = proposal.get("context")
            if not isinstance(context, dict):
                reasons.append("proposal_context_invalid")
            else:
                if context.get("verified_learning_snapshot_fingerprint") != value.get("learning_snapshot_fingerprint"):
                    reasons.append("proposal_snapshot_binding_mismatch")
                if context.get("verified_learning_journal_fingerprint") != value.get("journal_fingerprint"):
                    reasons.append("proposal_journal_binding_mismatch")

            expected_proposal = SafeEvolutionProposalEngine().propose(
                proposal.get("observations"),
                bound,
                component_version=proposal.get("component_version"),
                learned_outcomes=[],
                context=context,
            )
            if _canonical(expected_proposal) != _canonical(proposal):
                reasons.append("proposal_replay_mismatch")
        except (TypeError, ValueError, SnapshotBoundProposalError) as exc:
            reasons.append("preparation_replay_failed:" + str(exc))

        return SnapshotBoundProposalVerification(not reasons, tuple(dict.fromkeys(reasons)))

    @classmethod
    def verify_current(
        cls,
        preparation: Any,
        journal: EvolutionJournal,
    ) -> SnapshotBoundProposalVerification:
        reasons = list(cls.verify(preparation).reasons)
        if not isinstance(journal, EvolutionJournal):
            reasons.append("evolution_journal_required")
        elif isinstance(preparation, dict):
            current = EvolutionLearningSnapshot(journal).verify_current(preparation.get("learning_snapshot"))
            reasons.extend(current.reasons)
        else:
            reasons.append("preparation_must_be_object")
        return SnapshotBoundProposalVerification(not reasons, tuple(dict.fromkeys(reasons)))
