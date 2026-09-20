"""Programmatic proposal API and trusted-host journal compatibility actions."""
from __future__ import annotations

from pathlib import Path
from .evolution_journal import EvolutionJournal
from .safe_evolution_proposal_engine import EvolutionProposalError, SafeEvolutionProposalEngine, VERSION

COMPONENT_VERSION = VERSION
DEFAULT_JOURNAL_PATH = Path(".zoeos_runtime/evolution/evolution-journal.json")


def _input(payload, name, alias, default):
    if name in payload and alias in payload and payload[name] != payload[alias]:
        raise EvolutionProposalError("conflicting_input_alias:" + name)
    return payload.get(name, payload.get(alias, default))


def main(payload=None):
    payload = {} if payload is None else payload
    if not isinstance(payload, dict):
        raise EvolutionProposalError("payload_must_be_object")
    action = payload.get("action", "propose")
    if not isinstance(action, str):
        raise EvolutionProposalError("action_must_be_string")
    action = action.strip().lower()
    allowed = {"action", "observations", "verified_outcomes", "candidates", "improvement_candidates",
               "component_version", "proposal", "proposal_for_verification"}
    if action == "journal_append":
        allowed = {"action", "candidate_id", "proposal_fingerprint", "outcome", "validation_passed",
                   "rollback_performed", "starting_confidence", "evidence"}
    if set(payload) - allowed:
        raise EvolutionProposalError("unsupported_input_field")
    engine = SafeEvolutionProposalEngine()
    if action == "health":
        return {"ok": True, "skill_id": "evolution", "component_version": VERSION,
                "proposal_only": True, "repository_actions_allowed": False,
                "source_modification_allowed": False, "persistent_runtime_learning": True,
                "journal_path": str(DEFAULT_JOURNAL_PATH),
                "protected_invariants": sorted(engine.PROTECTED_INVARIANTS)}
    if action == "journal_status":
        return EvolutionJournal(DEFAULT_JOURNAL_PATH).status()
    if action == "journal_append":
        journal = EvolutionJournal(DEFAULT_JOURNAL_PATH)
        record = journal.append(**{key: value for key, value in payload.items() if key != "action"})
        return {"ok": True, "record": record, "status": journal.status(),
                "repository_actions_allowed": False, "source_modification_allowed": False}
    if action == "verify":
        return engine.verify(_input(payload, "proposal", "proposal_for_verification", {})).to_dict()
    if action != "propose":
        raise EvolutionProposalError("unsupported_evolution_action:" + action)
    return engine.propose(
        _input(payload, "observations", "verified_outcomes", []),
        _input(payload, "candidates", "improvement_candidates", []),
        component_version=payload.get("component_version"),
        context={"evidence_source": "caller_supplied_observations", "host_evidence_admitted": False},
    )
