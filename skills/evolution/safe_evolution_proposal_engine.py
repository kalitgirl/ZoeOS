"""Deterministic advisory proposals; hashes never confer execution authority."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import math
import re

from zoeos_integration.verified_outcome_learning import validate_outcome_evidence

VERSION = "0.2.0"
MAX_ITEMS = 2048
MAX_BYTES = 2 * 1024 * 1024
PROTECTED = frozenset({
    "canonical_zoe_identity", "single_zoe_avatar", "owner_authorization_boundary",
    "stable_validation_gate", "no_destructive_unreviewed_changes",
})
TRUE_FLAGS = ("proposal_only", "requires_validation_before_execution", "requires_rollback_plan", "requires_explicit_tests")
FALSE_FLAGS = ("repository_action_performed", "code_modified", "branch_created", "push_performed", "merge_performed", "promotion_performed")


class EvolutionProposalError(ValueError):
    pass


@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self):
        return asdict(self)


def canonical(value):
    try:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise EvolutionProposalError("invalid_json_value") from exc
    if len(raw) > MAX_BYTES:
        raise EvolutionProposalError("payload_too_large")
    return raw


def fingerprint(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def text(value, name, limit=2000, *, empty=False):
    if not isinstance(value, str) or len(value) > limit or (not empty and not value.strip()):
        raise EvolutionProposalError(name + "_invalid")
    return value.strip()


def strings(value, name, *, required=False):
    if not isinstance(value, list) or len(value) > 32 or (required and not value):
        raise EvolutionProposalError(name + "_invalid")
    return sorted(set(text(item, name, 500) for item in value))


def candidate(row):
    if not isinstance(row, dict):
        raise EvolutionProposalError("candidate_must_be_object")
    cid = text(row.get("candidate_id"), "candidate_id", 128)
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]*", cid):
        raise EvolutionProposalError("candidate_id_invalid")
    values = {}
    for key in ("benefit", "confidence", "reversibility", "testability", "risk"):
        value = row.get(key, 1 if key == "risk" else 0)
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
            raise EvolutionProposalError(key + "_must_be_0_to_1")
        values[key] = float(value)
    touched = strings(row.get("touches_invariants", []), "touches_invariants")
    if PROTECTED.intersection(touched):
        raise EvolutionProposalError("protected_invariant_change_forbidden")
    return {
        "candidate_id": cid, "title": text(row.get("title"), "candidate_title", 240),
        "summary": text(row.get("summary", ""), "candidate_summary", empty=True), **values,
        "required_tests": strings(row.get("required_tests"), "required_tests", required=True),
        "rollback_plan": text(row.get("rollback_plan"), "rollback_plan"),
        "touches_invariants": touched,
    }


def base_score(row):
    return round(.30 * row["benefit"] + .25 * row["confidence"] + .20 * row["testability"]
                 + .15 * row["reversibility"] - .35 * row["risk"], 6)


def learning_adjustment(successes, failures):
    return round(max(-.20, min(.12, .04 * successes - .06 * failures)), 6)


def development_outcomes(rows):
    """Check integrity/semantics and deduplicate attempts, not just fingerprints.

    Source authenticity is the host adapter's responsibility. A caller-created
    SHA-256 is not proof that tests ran or permission to execute anything.
    """
    if not isinstance(rows, list) or len(rows) > MAX_ITEMS:
        raise EvolutionProposalError("development_outcomes_invalid")
    seen = {}
    for row in rows:
        if not isinstance(row, dict):
            raise EvolutionProposalError("development_outcome_must_be_object")
        try:
            validate_outcome_evidence(row)
        except (TypeError, ValueError) as exc:
            raise EvolutionProposalError("development_outcome_invalid:" + str(exc)) from exc
        key = text(row["attempt_id"], "attempt_id", 240)
        text(row["candidate_key"], "candidate_key", 128)
        if key in seen and seen[key] != row:
            raise EvolutionProposalError("conflicting_development_attempt")
        seen[key] = row
    return [seen[key] for key in sorted(seen)]


class SafeEvolutionProposalEngine:
    PROTECTED_INVARIANTS = PROTECTED

    def propose(self, observations, candidates, *, component_version, learned_outcomes=None, context=None):
        version = text(component_version, "component_version", 128)
        # Clone before processing: proposals must not retain mutable caller data.
        inputs = json.loads(canonical({"observations": observations, "candidates": candidates,
                                      "learned_outcomes": [] if learned_outcomes is None else learned_outcomes,
                                      "context": {} if context is None else context}))
        obs = inputs["observations"]
        if not isinstance(obs, list) or len(obs) > MAX_ITEMS or not all(isinstance(x, dict) for x in obs):
            raise EvolutionProposalError("observations_invalid")
        for item in obs:
            if item.get("outcome") not in {"success", "failure", "blocked"}:
                raise EvolutionProposalError("observation_outcome_invalid")
        rows = inputs["candidates"]
        if not isinstance(rows, list) or not 1 <= len(rows) <= 64:
            raise EvolutionProposalError("candidate_set_required_or_too_large")
        normalized = [candidate(row) for row in rows]
        if len({row["candidate_id"] for row in normalized}) != len(normalized):
            raise EvolutionProposalError("duplicate_candidate_id")
        normalized.sort(key=lambda row: row["candidate_id"])
        outcomes = development_outcomes(inputs["learned_outcomes"])
        if not isinstance(inputs["context"], dict):
            raise EvolutionProposalError("context_must_be_object")
        ranked = []
        for row in normalized:
            evidence = [e for e in outcomes if e["candidate_key"] == row["candidate_id"]]
            successes = sum(e["outcome"] == "success" for e in evidence)
            failures = len(evidence) - successes
            adjustment = learning_adjustment(successes, failures)
            score = base_score(row)
            ranked.append({**row, "base_score": score, "learning_adjustment": adjustment,
                           "score": round(score + adjustment, 6),
                           "learning": {"successes": successes, "failures": failures,
                                        "evidence_fingerprints": [e["fingerprint_sha256"] for e in evidence]}})
        ranked.sort(key=lambda row: (row["score"], row["confidence"], row["candidate_id"]), reverse=True)
        failures = sum(x["outcome"] == "failure" for x in obs)
        out = {
            "schema_version": 2, "component_version": version,
            "record_kind": "zoeos_safe_evolution_proposal",
            "observations": obs, "candidate_inputs": normalized, "learned_outcomes": outcomes,
            "context": inputs["context"], "ranked_candidates": ranked, "selected_candidate": ranked[0],
            "learning_summary": {
                "observations_seen": len(obs), "successful_changes_seen": sum(x["outcome"] == "success" for x in obs),
                "failed_changes_seen": failures, "blocked_executions_seen": sum(x["outcome"] == "blocked" for x in obs),
                "failure_rate": round(failures / max(1, len(obs)), 6),
                "unique_development_outcomes": len(outcomes),
            },
            "selection_rule": "base_score_plus_bounded_candidate_outcome_adjustment",
            "protected_invariants": sorted(PROTECTED),
            **{key: True for key in TRUE_FLAGS}, **{key: False for key in FALSE_FLAGS},
        }
        out["evolution_proposal_fingerprint"] = fingerprint(out)
        return out

    @staticmethod
    def verify(proposal):
        try:
            if not isinstance(proposal, dict):
                raise EvolutionProposalError("proposal_must_be_object")
            p = json.loads(canonical(proposal))
            claimed = p.pop("evolution_proposal_fingerprint", None)
            if not isinstance(claimed, str) or not re.fullmatch(r"[0-9a-f]{64}", claimed):
                raise EvolutionProposalError("evolution_proposal_fingerprint_missing")
            if fingerprint(p) != claimed:
                raise EvolutionProposalError("evolution_proposal_fingerprint_mismatch")
            if type(p.get("schema_version")) is not int:
                raise EvolutionProposalError("schema_version")
            if p["schema_version"] == 2:
                expected = SafeEvolutionProposalEngine().propose(
                    p["observations"], p["candidate_inputs"], component_version=p["component_version"],
                    learned_outcomes=p["learned_outcomes"], context=p["context"],
                )
                if canonical(expected) != canonical(proposal):
                    raise EvolutionProposalError("proposal_content_mismatch")
            elif p["schema_version"] == 1:
                # Legacy artifacts remain checkable, but contain no replayable ranking inputs.
                selected = candidate(p.get("selected_candidate"))
                score = p["selected_candidate"].get("score")
                if type(score) not in (int, float) or score != base_score(selected):
                    raise EvolutionProposalError("candidate_score_mismatch")
                text(p.get("component_version"), "component_version", 128)
                if p.get("record_kind") != "zoeos_safe_evolution_proposal":
                    raise EvolutionProposalError("record_kind")
                if not PROTECTED.issubset(strings(p.get("protected_invariants"), "protected_invariants")):
                    raise EvolutionProposalError("protected_invariants_missing")
                if any(p.get(key) is not True for key in TRUE_FLAGS) or any(p.get(key) is not False for key in FALSE_FLAGS):
                    raise EvolutionProposalError("proposal_authority_flags_invalid")
            else:
                raise EvolutionProposalError("schema_version")
            return Verification(True)
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError) as exc:
            return Verification(False, (str(exc),))
