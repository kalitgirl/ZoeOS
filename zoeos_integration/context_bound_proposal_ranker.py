from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class ContextBoundProposalRankerError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class ContextBoundProposalRanker:
    """Rank bounded candidates only from a fingerprint-valid ZoeOS proposal context."""

    PROTECTED_INVARIANTS = {
        "canonical_zoe_identity",
        "single_zoe_avatar",
        "owner_authorization_boundary",
        "stable_validation_gate",
        "no_destructive_unreviewed_changes",
    }

    @staticmethod
    def _verify_context(context):
        c = dict(context or {})
        reasons = []
        fp = str(c.get("proposal_context_fingerprint") or "")
        material = dict(c)
        material.pop("proposal_context_fingerprint", None)
        if c.get("schema_version") != 1:
            reasons.append("context_schema_version")
        if len(fp) != 64:
            reasons.append("proposal_context_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("proposal_context_fingerprint_mismatch")
        if c.get("read_only_context") is not True:
            reasons.append("read_only_context_required")
        if c.get("execution_authorized") is not False:
            reasons.append("context_execution_authorized_must_be_false")
        if c.get("new_proposal_permitted") is not True:
            reasons.append("new_proposal_not_permitted")
        if c.get("blockers"):
            reasons.append("context_blockers_present")
        if c.get("clean_repository") is not True:
            reasons.append("clean_repository_required")
        if c.get("protected_branch") is not False:
            reasons.append("protected_branch_rejected")
        if not c.get("reusable_rules"):
            reasons.append("reusable_rules_required")
        if c.get("proposal_posture") not in {"normal", "conservative"}:
            reasons.append("proposal_posture_invalid")
        for key in (
            "code_modified",
            "repository_action_performed",
            "network_action_performed",
            "project_command_executed",
            "commit_created",
            "push_performed",
        ):
            if c.get(key) is not False:
                reasons.append(key + "_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def rank(self, context, candidates, *, component_version):
        c = dict(context or {})
        rows = [dict(x or {}) for x in (candidates or [])]
        reasons = list(self._verify_context(c))
        if not rows:
            reasons.append("candidate_set_required")
        if len(rows) > 32:
            reasons.append("candidate_set_too_large")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        seen = set()
        normalized = []
        historical_failure_rate = float(c.get("historical_failure_rate") or 0)
        posture_penalty = 0.10 if c.get("proposal_posture") == "conservative" else 0.0
        learned_rules = set(str(x) for x in c.get("reusable_rules") or [])

        for row in rows:
            candidate_id = str(row.get("candidate_id") or "").strip()
            title = str(row.get("title") or "").strip()
            if not candidate_id:
                reasons.append("candidate_id_required")
            if candidate_id in seen:
                reasons.append("duplicate_candidate_id")
            seen.add(candidate_id)
            if not title:
                reasons.append("candidate_title_required")

            values = {}
            for key, default in (
                ("benefit", 0),
                ("confidence", 0),
                ("reversibility", 0),
                ("testability", 0),
                ("risk", 1),
            ):
                try:
                    values[key] = float(row.get(key, default))
                except (TypeError, ValueError):
                    values[key] = -1
                if not 0 <= values[key] <= 1:
                    reasons.append(key + "_must_be_0_to_1")

            tests = [str(x).strip() for x in (row.get("required_tests") or []) if str(x).strip()]
            rollback = str(row.get("rollback_plan") or "").strip()
            if not tests:
                reasons.append("required_tests_missing")
            if not rollback:
                reasons.append("rollback_plan_missing")

            touched = set(str(x) for x in (row.get("touches_invariants") or []))
            if touched & self.PROTECTED_INVARIANTS:
                reasons.append("protected_invariant_change_forbidden")

            candidate_rules = set(str(x) for x in (row.get("satisfies_rules") or []))
            matched = len(candidate_rules & learned_rules)
            total_rules = max(1, len(learned_rules))
            rule_alignment = matched / total_rules
            adaptive_risk = min(
                1.0,
                values["risk"]
                + 0.30 * historical_failure_rate
                + posture_penalty
                + 0.15 * (1 - rule_alignment),
            )
            score = (
                0.30 * values["benefit"]
                + 0.24 * values["confidence"]
                + 0.19 * values["testability"]
                + 0.14 * values["reversibility"]
                + 0.13 * rule_alignment
                - 0.35 * adaptive_risk
            )
            normalized.append({
                "candidate_id": candidate_id,
                "title": title,
                "summary": str(row.get("summary") or "").strip(),
                "benefit": round(values["benefit"], 6),
                "confidence": round(values["confidence"], 6),
                "reversibility": round(values["reversibility"], 6),
                "testability": round(values["testability"], 6),
                "base_risk": round(values["risk"], 6),
                "adaptive_risk": round(adaptive_risk, 6),
                "rule_alignment": round(rule_alignment, 6),
                "matched_reusable_rules": sorted(candidate_rules & learned_rules),
                "required_tests": tests,
                "rollback_plan": rollback,
                "touches_invariants": sorted(touched),
                "score": round(score, 6),
            })

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise ContextBoundProposalRankerError("|".join(reasons))

        ranked = sorted(normalized, key=lambda x: (-x["score"], -x["confidence"], x["candidate_id"]))
        result = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "zoeos_context_bound_proposal_ranking",
            "source_proposal_context_fingerprint": c["proposal_context_fingerprint"],
            "source_head_sha": c["head_sha"],
            "source_branch": c["current_branch"],
            "proposal_posture": c["proposal_posture"],
            "historical_failure_rate": round(historical_failure_rate, 6),
            "reusable_rules": sorted(learned_rules),
            "ranked_candidates": ranked,
            "selected_candidate": ranked[0],
            "selection_rule": "benefit_confidence_testability_reversibility_rule_alignment_minus_adaptive_risk",
            "protected_invariants": sorted(self.PROTECTED_INVARIANTS),
            "context_binding_verified": True,
            "tests_and_rollback_required": True,
            "ranking_only": True,
            "execution_authorized": False,
            "code_modified": False,
            "repository_action_performed": False,
            "network_action_performed": False,
            "project_command_executed": False,
            "commit_created": False,
            "push_performed": False,
        }
        result["context_bound_ranking_fingerprint"] = _sha256(_canonical(result))
        return result

    @staticmethod
    def verify(result):
        r = dict(result or {})
        reasons = []
        fp = str(r.get("context_bound_ranking_fingerprint") or "")
        material = dict(r)
        material.pop("context_bound_ranking_fingerprint", None)
        if r.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("context_bound_ranking_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("context_bound_ranking_fingerprint_mismatch")
        if not r.get("ranked_candidates"):
            reasons.append("ranked_candidates_required")
        if not dict(r.get("selected_candidate") or {}).get("candidate_id"):
            reasons.append("selected_candidate_required")
        for key in ("context_binding_verified", "tests_and_rollback_required", "ranking_only"):
            if r.get(key) is not True:
                reasons.append(key + "_required")
        if r.get("execution_authorized") is not False:
            reasons.append("execution_authorized_must_be_false")
        for key in (
            "code_modified",
            "repository_action_performed",
            "network_action_performed",
            "project_command_executed",
            "commit_created",
            "push_performed",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
