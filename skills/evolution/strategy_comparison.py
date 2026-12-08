"""Read-only sensitivity analysis of verified Evolution proposal rankings."""
from __future__ import annotations

from .safe_evolution_proposal_engine import SafeEvolutionProposalEngine, EvolutionProposalError

# Alternative policy views, not calibrated probabilities or execution gates.
PROFILES = {
    "balanced": (.30,.25,.20,.15,.35),
    "risk_first": (.20,.25,.25,.25,.65),
    "benefit_first": (.50,.20,.15,.10,.35),
    "validation_first": (.20,.20,.40,.20,.45),
}
AXES = ("benefit","confidence","testability","reversibility")


def _score(row, weights):
    return round(sum(row[a]*w for a,w in zip(AXES,weights[:4]))
                 - row["risk"]*weights[4] + row["learning_adjustment"],6)


def _dominates(a,b):
    # Outcome adjustment is also an axis, so evidence is not silently ignored.
    higher=(*AXES,"learning_adjustment")
    return (all(a[k]>=b[k] for k in higher) and a["risk"]<=b["risk"]
            and (any(a[k]>b[k] for k in higher) or a["risk"]<b["risk"]))


def compare_strategies(proposal):
    """Replay the original proposal first; do not mutate or authorize it."""
    if not isinstance(proposal,dict) or proposal.get("schema_version")!=2:
        raise EvolutionProposalError("replayable_proposal_required")
    verified=SafeEvolutionProposalEngine.verify(proposal)
    if not verified.ok:
        raise EvolutionProposalError("strategy_source_verification_failed")
    rows=proposal["ranked_candidates"]
    baseline=proposal["selected_candidate"]["candidate_id"]
    views={}
    for name,weights in PROFILES.items():
        score = (lambda r: r["score"]) if name=="balanced" else (lambda r: _score(r,weights))
        ranked=sorted(rows,key=lambda r:(score(r),r["confidence"],r["candidate_id"]),reverse=True)
        views[name]={"preferred":ranked[0]["candidate_id"],
                     "scores":[{"candidate_id":r["candidate_id"],"score":score(r)} for r in ranked]}
    alternatives=[]
    for row in rows:
        cid=row["candidate_id"]
        dominated=sorted(r["candidate_id"] for r in rows if _dominates(r,row))
        wins=[name for name,view in views.items() if view["preferred"]==cid]
        alternatives.append({"candidate_id":cid,"dominated_by":dominated,"profiles_preferred":wins,
                             "risk":row["risk"],"testability":row["testability"],
                             "verified_outcomes":row["learning"]["successes"]+row["learning"]["failures"]})
    return {"source_fingerprint":proposal["evolution_proposal_fingerprint"],
            "original_selection":baseline,"profiles":views,"alternatives":alternatives,
            "selection_stable":all(v["preferred"]==baseline for v in views.values()),
            "advisory_only":True,"approval_required":True,"execution_authorized":False}
