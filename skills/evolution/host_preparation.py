"""Read-only host adapter for the immutable snapshot-bound Evolution preparer."""
from __future__ import annotations

from copy import deepcopy

from zoeos_integration.project_state_snapshot import ProjectStateSnapshot
from .evolution_journal import EvolutionJournal
from .learning_snapshot import EvolutionLearningSnapshot
from .safe_evolution_proposal_engine import SafeEvolutionProposalEngine
from .snapshot_bound_proposal import SnapshotBoundProposalPreparer


def prepare_host_proposal(root, journal_path, observations, candidates, context, component_version):
    """Use only host-owned inputs; return no executable or persistable authority.

    ``EvolutionRunner`` selects the paths and reads bounded evidence. This is not
    a chat-callable arbitrary-path API. The distinct source kind deliberately
    prevents the older executor from accepting a proposal stripped of its
    snapshot preparation and freshness checks.
    """
    context = deepcopy(context)
    context["evidence_source"] = "host_verified_learning_snapshot"
    journal = EvolutionJournal(journal_path)
    snapshot = EvolutionLearningSnapshot(journal).capture()
    if context["ci_evidence"]["journal_fingerprint"] != snapshot["journal_fingerprint"]:
        raise ValueError("Evolution history changed while the learning snapshot was being captured.")
    preparation = SnapshotBoundProposalPreparer().prepare(
        journal=journal, snapshot=snapshot, observations=observations,
        candidates=candidates, component_version=component_version, context=context,
    )
    proposal = preparation["proposal"]
    proposal_verification = SafeEvolutionProposalEngine.verify(proposal)
    if not proposal_verification.ok:
        raise ValueError("Evolution proposal failed its replay verification.")
    # Capture exactly the original scope again, after preparing the proposal.
    source = context["source_snapshot"]
    if ProjectStateSnapshot(root).capture(list(source["files"]) + source["missing"]) != source:
        raise ValueError("Evolution source changed while the proposal was being prepared.")
    verification = SnapshotBoundProposalPreparer.verify_current(preparation, journal)
    if not verification.ok:
        raise ValueError("Evolution preparation failed current-snapshot verification: " + "|".join(verification.reasons))
    selected = proposal["selected_candidate"]
    binding = preparation["learning_bindings"].get(selected["candidate_id"])
    explanation = (
        "The current journal records confidence of " + f"{binding['verified_snapshot_confidence']:.0%}" + " for this candidate."
        if binding else "There is no journal confidence recorded for this candidate, so its declared confidence is retained."
    )
    if context["ci_evidence"]["metadata_only_records"]:
        explanation += " The journal includes earlier metadata-only records; their confidence is advisory and does not prove a CI run passed."
    message = (
        "My prepared next Evolution step: " + selected["title"] + ".\n\n" +
        "Prepared from a current, verified Evolution Journal snapshot. " + explanation +
        "\n\nPlan: " + selected["summary"] + "\n\nRequired tests:\n" +
        "\n".join("• " + name for name in selected["required_tests"]) +
        "\n\nRollback: " + selected["rollback_plan"] +
        "\n\nThis is a proposal for review; no code has been changed."
    )
    return {"proposal": proposal, "preparation": preparation,
            "preparation_verification": verification.to_dict(),
            "verification": proposal_verification.to_dict(), "message": message}
