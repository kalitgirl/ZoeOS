"""Host-bound Evolution service: read real evidence and return advisory proposals."""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

from zoeos_integration.project_state_snapshot import ProjectStateSnapshot
from .evidence import evolution_snapshot, execution_snapshot, outcome_snapshot
from .ci_learning import JOURNAL_PATH
from .host_preparation import prepare_host_proposal
from .safe_evolution_proposal_engine import SafeEvolutionProposalEngine, VERSION, development_outcomes, learning_adjustment

PERMISSIONS = frozenset({"files.read"})
CONTEXT_PATHS = (
    "ZOEOS_SYSTEM_MANIFEST.json", "skills/evolution/manifest.json", "skills/evolution/candidates.json",
    "skills/evolution/safe_evolution_proposal_engine.py", "skills/evolution/evidence.py",
    "skills/evolution/service.py", "zoeos_integration/verified_outcome_learning.py",
    "skills/evolution/evolution_journal.py", "skills/evolution/ci_learning.py", "skills/evolution/runtime_store.py",
    "zoeos_integration/execution_learning.py", "zoeos_integration/cognitive_session.py", "zoeos_ui/server.py",
    "zoeos_integration/evolution_executor.py", "zoeos_integration/zoecode_host.py",
    "skills/evolution/learning_snapshot.py", "skills/evolution/snapshot_bound_proposal.py",
    "skills/evolution/host_preparation.py",
    "zoeos_integration/evolution_locks.py",
)
NATURAL_PATTERNS = (
    r"\bwhat should (?:we|you|zoe) improve next\b",
    r"\b(?:review|show|check) (?:your|zoe'?s|zoeos) (?:evolution|development progress|learning progress)\b",
    r"\bwhat have you learned from (?:recent )?(?:changes|development|skill executions)\b",
    r"\bprepare (?:my |our |your |the )?next evolution step\b",
)


def chat_payload(message):
    raw = str(message or "").strip()
    clean = re.sub(r"^(?:/skill\s+evolution\b|zoe\s+evolution\b)\s*:?\s*", "", raw, flags=re.I).strip().lower()
    if clean in {"", "propose", "next", "recommend"}:
        return {"action": "propose"}
    if clean in {"strategy", "compare strategies"}:
        return {"action": "strategy"}
    if clean == "prepare" or re.search(NATURAL_PATTERNS[3], raw, re.I):
        return {"action": "prepare"}
    if clean in {"help", "status", "health"}:
        return {"action": "status" if clean == "health" else clean}
    if re.search(NATURAL_PATTERNS[0], raw, re.I):
        return {"action": "propose"}
    if any(re.search(pattern, raw, re.I) for pattern in NATURAL_PATTERNS[1:]):
        return {"action": "status"}
    return {"_input_error": "Ask Evolution for help, status, a proposal, or to prepare the next Evolution step. Evidence is read from ZoeOS's own records."}


class EvolutionRunner:
    def __init__(self, project_root, *, execution_path=None, outcome_path=None, ci_sync=None):
        self.root = Path(project_root).resolve()
        runtime = self.root / ".zoeos_runtime"
        self.execution_path = Path(execution_path) if execution_path is not None else runtime / "execution_learning.jsonl"
        self.outcome_path = Path(outcome_path) if outcome_path is not None else runtime / "verified_development_outcomes.jsonl"
        self.evolution_path = self.root / JOURNAL_PATH
        self.ci_sync = ci_sync

    def health(self):
        return {"ok": True, "skill_id": "evolution", "component_version": VERSION,
                "proposal_only": True, "repository_actions_allowed": False,
                "ci_learning": self.ci_sync.status() if self.ci_sync is not None else {"state": "not_configured"},
                "message": "Evolution is connected and can prepare local improvement proposals."}

    def _sources(self):
        try:
            outcomes, development = outcome_snapshot(self.outcome_path)
            ci_outcomes, ci_evidence = evolution_snapshot(self.evolution_path)
            executions, execution = execution_snapshot(self.execution_path)
            return development_outcomes(outcomes + ci_outcomes), executions, {"development": development, "execution": execution, "ci": ci_evidence}
        except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
            raise ValueError("Evolution cannot use the recorded history because its validation failed: " + str(exc)) from exc

    def _diagnostics(self, executions):
        grouped = defaultdict(list)
        for record in executions:
            grouped[record["skill_id"]].append(record)
        candidates = []
        for skill_id, rows in sorted(grouped.items()):
            counts = Counter(row["status"] for row in rows)
            problems = counts["failed"] + counts["blocked"]
            if not problems:
                continue
            candidates.append({
                "candidate_id": "diagnose_" + skill_id,
                "title": "Investigate " + skill_id.replace("_", " ") + " execution problems",
                "summary": f"The recorded window contains {counts['failed']} failed and {counts['blocked']} blocked {skill_id} executions. Reproduce one recorded problem and propose a small corrective change.",
                "benefit": min(.9, .65 + .05 * problems), "confidence": .75,
                "testability": .9, "reversibility": .95, "risk": .1,
                "required_tests": ["Regression reproducing the recorded " + skill_id + " problem before changing it.",
                                   "tests/test_evolution.py"],
                "rollback_plan": "Revert the isolated corrective change and retain the original execution evidence.",
                "touches_invariants": [],
            })
        # Bound candidates without quietly dropping the most recurrent problem.
        candidates.sort(key=lambda row: (-row["benefit"], row["candidate_id"]))
        return candidates[:32]

    def execute(self, payload=None):
        payload = {"action": "propose"} if payload is None else payload
        if not isinstance(payload, dict) or set(payload) - {"action", "_input_error"}:
            raise ValueError("Evolution accepts only a host action; chat cannot supply evidence, paths, scores or permissions.")
        if payload.get("_input_error"):
            raise ValueError(payload["_input_error"])
        action = payload.get("action", "propose")
        if action == "help":
            return {**self.health(), "action": "help", "message": (
                "Ask me 'What should we improve next?' or 'Review your development progress'. "
                "I use recorded skill outcomes and verified development history to explain a testable next step. "
                "Say 'Prepare my next Evolution step' to use a current verified learning snapshot. "
                "Use /skill evolution strategy to compare alternative ranking priorities. "
                "A proposal does not change code."
            )}
        if action not in {"status", "propose", "prepare", "strategy"}:
            raise ValueError("Unsupported Evolution action.")
        outcomes, executions, evidence = self._sources()
        counts = Counter(row["status"] for row in executions)
        if action == "status":
            stats = defaultdict(Counter)
            for row in outcomes:
                stats[row["candidate_key"]][row["outcome"]] += 1
            learned = [{"candidate_id": key, "successes": value["success"], "failures": value["failure"],
                        "ranking_adjustment": learning_adjustment(value["success"], value["failure"])}
                       for key, value in sorted(stats.items())]
            details = "\n\nDevelopment learning:\n" + "\n".join(
                f"• {row['candidate_id'].replace('_', ' ')}: {row['successes']} successful, {row['failures']} failed; ranking adjustment {row['ranking_adjustment']:+.2f}."
                for row in learned[:5]
            ) if learned else "\n\nThere are no verified development outcomes yet."
            if len(learned) > 5:
                details += f"\n{len(learned) - 5} further candidates have recorded development outcomes."
            details += f"\n\nEvolution Journal: {evidence['ci']['records_used']} CI outcomes and {evidence['ci']['metadata_only_records']} earlier metadata-only records."
            sync = self.health()["ci_learning"]
            details += "\nAutomatic CI learning: " + sync["state"].replace("_", " ") + "."
            if sync["state"] == "error":
                details += " The last sync failed; these results use previously verified history."
            return {**self.health(), "action": "status", "evidence": evidence,
                    "development_learning": learned,
                    "message": f"Evolution is connected. I can use {len(outcomes)} unique development outcomes and {len(executions)} skill executions in the current history window ({counts['succeeded']} succeeded, {counts['failed']} failed, {counts['blocked']} blocked)." + details + "\n\nAsk me what we should improve next."}
        catalogue = self.root / "skills/evolution/candidates.json"
        if catalogue.stat().st_size > 64 * 1024:
            raise ValueError("Evolution candidate catalogue exceeds its size limit.")
        with catalogue.open("rb") as handle:
            catalogue_bytes = handle.read(64 * 1024 + 1)
        if len(catalogue_bytes) > 64 * 1024:
            raise ValueError("Evolution candidate catalogue exceeds its size limit.")
        candidates = json.loads(catalogue_bytes)
        if not isinstance(candidates, list) or len(candidates) > 32:
            raise ValueError("Evolution candidate catalogue must contain at most 32 candidates.")
        diagnostics = self._diagnostics(executions)
        candidates += diagnostics
        observations = [{"outcome": {"succeeded": "success", "failed": "failure", "blocked": "blocked"}[r["status"]],
                         "source": "host_execution_journal", "event_id": r["execution_id"], "skill_id": r["skill_id"],
                         "record_hash": r["record_hash"]} for r in executions]
        snapshot = ProjectStateSnapshot(self.root).capture(CONTEXT_PATHS)
        catalogue_hash = hashlib.sha256(catalogue_bytes).hexdigest()
        if snapshot["files"].get("skills/evolution/candidates.json", {}).get("sha256") != catalogue_hash:
            raise ValueError("Evolution's candidate catalogue changed while the proposal was being prepared.")
        # These are scoped source hashes, not a claim about the repository HEAD.
        context = {"evidence_source": "host_journal_snapshots", "source_snapshot": snapshot,
                   "snapshot_scope": "evolution_runtime_and_inputs", "development_evidence": evidence["development"],
                   "ci_evidence": evidence["ci"],
                   "execution_record_hashes": evidence["execution"]["record_hashes"],
                   "history_window_limit": evidence["execution"]["window_limit"]}
        if action == "prepare":
            prepared = prepare_host_proposal(
                self.root, self.evolution_path, observations, candidates, context, VERSION,
            )
            health = self.health()
            if health["ci_learning"]["state"] == "error":
                prepared["message"] += "\n\nThe last CI sync failed. This preparation uses previously verified local history and may not include newer validation results."
            return {**health, "action": "prepare", "evidence": evidence, **prepared}
        proposal = SafeEvolutionProposalEngine().propose(observations, candidates, component_version=VERSION,
                                                       learned_outcomes=outcomes, context=context)
        verification = SafeEvolutionProposalEngine.verify(proposal)
        if not verification.ok:
            raise ValueError("Evolution proposal failed its replay verification.")
        if action == "strategy":
            from .strategy_comparison import compare_strategies
            comparison = compare_strategies(proposal)
            lines = ["Strategy comparison (advisory; no changes applied):"]
            for name, view in comparison["profiles"].items():
                lines.append(f"- {name}: {view['preferred']}")
            lines.append("The original selection is stable across these policy views." if comparison["selection_stable"] else "The preferred candidate changes with the ranking priorities; review the trade-offs before choosing.")
            return {**self.health(), "action": "strategy", "comparison": comparison,
                    "proposal": proposal, "evidence": evidence, "verification": verification.to_dict(),
                    "message": "\n".join(lines)}
        selected = proposal["selected_candidate"]
        learning = selected["learning"]
        if selected["candidate_id"] in {row["candidate_id"] for row in diagnostics}:
            reason = "This suggestion is based on recorded execution problems. " + selected["summary"]
        elif learning["successes"] or learning["failures"]:
            reason = selected["summary"]
        else:
            reason = "This is a suggestion from the maintained development backlog. There are no matching verified development outcomes for it yet."
        if learning["successes"] or learning["failures"]:
            reason += f" Verified results for this candidate: {learning['successes']} successful, {learning['failures']} failed; ranking adjustment {selected['learning_adjustment']:+.2f}."
        alternatives = [row for row in proposal["ranked_candidates"]
                        if row["candidate_id"] != selected["candidate_id"]
                        and (row["learning"]["successes"] or row["learning"]["failures"])]
        if alternatives:
            reason += "\n\nOther candidate results considered:\n" + "\n".join(
                f"• {row['title']}: {row['learning']['successes']} successful, {row['learning']['failures']} failed; ranking adjustment {row['learning_adjustment']:+.2f}."
                for row in alternatives[:3]
            )
        if self.health()["ci_learning"]["state"] == "error":
            reason += "\n\nThe last CI sync failed. This recommendation uses previously verified history and may not include newer validation results."
        message = ("My suggested next step: " + selected["title"] + ".\n\n" + reason +
                   "\n\nPlan: " + selected["summary"] + "\n\nRequired tests:\n" +
                   "\n".join("• " + name for name in selected["required_tests"]) +
                   "\n\nRollback: " + selected["rollback_plan"] + "\n\nThis is a proposal; no code has been changed.")
        return {**self.health(), "action": "propose", "proposal": proposal, "evidence": evidence,
                "verification": verification.to_dict(), "message": message}
