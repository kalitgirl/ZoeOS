from __future__ import annotations

from .safe_evolution_proposal_engine import SafeEvolutionProposalEngine


def main(payload=None):
    """ZoeOS entrypoint for the proposal-only Evolution skill."""
    payload = dict(payload or {})
    action = str(payload.get("action") or "propose").strip().lower()
    engine = SafeEvolutionProposalEngine()

    if action == "health":
        return {
            "ok": True,
            "skill_id": "evolution",
            "component_version": "0.1.0",
            "proposal_only": True,
            "repository_actions_allowed": False,
            "protected_invariants": sorted(engine.PROTECTED_INVARIANTS),
        }

    if action == "verify":
        verification = engine.verify(payload.get("proposal") or {})
        return verification.to_dict()

    if action != "propose":
        raise ValueError(f"unsupported_evolution_action:{action}")

    return engine.propose(
        payload.get("observations") or [],
        payload.get("candidates") or [],
        component_version=payload.get("component_version"),
    )
