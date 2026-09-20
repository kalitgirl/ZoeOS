from __future__ import annotations

from pathlib import Path

from .evolution_journal import EvolutionJournal
from .safe_evolution_proposal_engine import SafeEvolutionProposalEngine


COMPONENT_VERSION = "0.2.0"
DEFAULT_JOURNAL_PATH = Path(".zoeos_runtime/evolution/evolution-journal.json")


def _journal() -> EvolutionJournal:
    return EvolutionJournal(DEFAULT_JOURNAL_PATH)


def main(payload=None):
    """ZoeOS entrypoint for bounded Evolution proposals and verified-outcome learning."""
    payload = dict(payload or {})
    action = str(payload.get("action") or "propose").strip().lower()
    engine = SafeEvolutionProposalEngine()

    if action == "health":
        return {
            "ok": True,
            "skill_id": "evolution",
            "component_version": COMPONENT_VERSION,
            "proposal_only": True,
            "repository_actions_allowed": False,
            "source_modification_allowed": False,
            "persistent_runtime_learning": True,
            "journal_path": str(DEFAULT_JOURNAL_PATH),
            "protected_invariants": sorted(engine.PROTECTED_INVARIANTS),
        }

    if action == "verify":
        verification = engine.verify(payload.get("proposal") or {})
        return verification.to_dict()

    if action == "journal_status":
        return _journal().status()

    if action == "journal_append":
        record = _journal().append(
            candidate_id=payload.get("candidate_id"),
            proposal_fingerprint=payload.get("proposal_fingerprint"),
            outcome=payload.get("outcome"),
            validation_passed=payload.get("validation_passed"),
            rollback_performed=payload.get("rollback_performed"),
            starting_confidence=payload.get("starting_confidence"),
            evidence=payload.get("evidence"),
        )
        return {
            "ok": True,
            "record": record,
            "status": _journal().status(),
            "repository_actions_allowed": False,
            "source_modification_allowed": False,
        }

    if action != "propose":
        raise ValueError(f"unsupported_evolution_action:{action}")

    return engine.propose(
        payload.get("observations") or [],
        payload.get("candidates") or [],
        component_version=payload.get("component_version"),
    )
