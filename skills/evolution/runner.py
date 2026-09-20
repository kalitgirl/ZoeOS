"""Pure proposal API. The ChatBox uses service.EvolutionRunner for host evidence."""
from __future__ import annotations

from .safe_evolution_proposal_engine import EvolutionProposalError, SafeEvolutionProposalEngine, VERSION


def _input(payload, name, alias, default):
    if name in payload and alias in payload and payload[name] != payload[alias]:
        raise EvolutionProposalError("conflicting_input_alias:" + name)
    return payload.get(name, payload.get(alias, default))


def main(payload=None):
    payload = {} if payload is None else payload
    if not isinstance(payload, dict):
        raise EvolutionProposalError("payload_must_be_object")
    allowed = {"action", "observations", "verified_outcomes", "candidates", "improvement_candidates",
               "component_version", "proposal", "proposal_for_verification"}
    if set(payload) - allowed:
        raise EvolutionProposalError("unsupported_input_field")
    action = payload.get("action", "propose")
    if not isinstance(action, str):
        raise EvolutionProposalError("action_must_be_string")
    action = action.strip().lower()
    engine = SafeEvolutionProposalEngine()
    if action == "health":
        return {"ok": True, "skill_id": "evolution", "component_version": VERSION,
                "proposal_only": True, "repository_actions_allowed": False,
                "protected_invariants": sorted(engine.PROTECTED_INVARIANTS)}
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
