from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib
import json

class StableParentFallbackSelectorError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(v):
    return json.dumps(
        v,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class StableParentFallbackSelector:
    """
    Select the newest exact-SHA repository-verified stable parent from a
    bounded set of repository-verification guard decisions.

    Pending, missing, queued, in-progress, and completed non-success
    candidates are explicitly skipped. Selection is deterministic and
    advisory-only.
    """

    def __init__(self, *, max_candidates=64):
        self.max_candidates = int(max_candidates)
        if self.max_candidates < 1 or self.max_candidates > 512:
            raise StableParentFallbackSelectorError(
                "max_candidates_must_be_between_1_and_512"
            )

    @staticmethod
    def _verify_guard(d):
        d = dict(d or {})
        reasons = []
        fp = str(d.get("repository_verification_guard_fingerprint") or "")
        material = dict(d)
        material.pop("repository_verification_guard_fingerprint", None)

        if d.get("schema_version") != 1:
            reasons.append("guard_schema_version")
        if len(fp) != 64:
            reasons.append("guard_fingerprint_missing")
        elif _sha(_canonical(material)) != fp:
            reasons.append("guard_fingerprint_mismatch")

        expected = (
            d.get("status") == "completed"
            and d.get("conclusion") == "success"
        )
        if d.get("eligible_as_stable_parent") is not expected:
            reasons.append("guard_stability_claim_mismatch")
        if len(str(d.get("candidate_sha") or "")) != 40:
            reasons.append("candidate_sha_required")
        if d.get("decision_advisory_only") is not True:
            reasons.append("guard_must_be_advisory")

        return tuple(dict.fromkeys(reasons))

    def select(self, decisions, *, component_version):
        rows = [dict(x or {}) for x in (decisions or [])]
        reasons = []

        if not rows:
            reasons.append("candidate_decisions_required")
        if len(rows) > self.max_candidates:
            reasons.append("candidate_limit_exceeded")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        seen = set()
        for row in rows:
            reasons.extend(self._verify_guard(row))
            sha = str(row.get("candidate_sha") or "")
            if sha in seen:
                reasons.append("duplicate_candidate_sha")
            seen.add(sha)

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise StableParentFallbackSelectorError("|".join(reasons))

        eligible = [
            row for row in rows
            if row["eligible_as_stable_parent"] is True
        ]
        if not eligible:
            raise StableParentFallbackSelectorError(
                "no_verified_stable_parent_available"
            )

        selected = max(
            eligible,
            key=lambda row: (
                int(row.get("validation_number") or 0),
                int(row.get("validation_run") or 0),
                str(row["candidate_sha"]),
            ),
        )

        skipped = sorted(
            [
                {
                    "candidate_sha": row["candidate_sha"],
                    "classification": row["classification"],
                    "status": row["status"],
                    "conclusion": row["conclusion"],
                    "reason": row["next_safe_action"],
                }
                for row in rows
                if row["candidate_sha"] != selected["candidate_sha"]
            ],
            key=lambda x: x["candidate_sha"],
        )

        result = {
            "schema_version": 1,
            "component_version": str(component_version),
            "decision_kind": "stable_parent_fallback_selection",
            "candidate_count": len(rows),
            "eligible_count": len(eligible),
            "selected_parent_sha": selected["candidate_sha"],
            "selected_validation_run":
                int(selected.get("validation_run") or 0),
            "selected_validation_number":
                int(selected.get("validation_number") or 0),
            "selected_classification":
                selected["classification"],
            "skipped_candidates": skipped,
            "selection_rule":
                "highest_completed_success_validation_then_run_then_sha",
            "pending_candidates_are_skipped": True,
            "completed_non_success_candidates_are_skipped": True,
            "fallback_to_latest_verified_stable": True,
            "decision_advisory_only": True,
            "repository_action_performed": False,
            "branch_creation_performed": False,
            "promotion_performed": False,
        }
        result["stable_parent_selection_fingerprint"] = _sha(
            _canonical(result)
        )
        return result

    @staticmethod
    def verify(result):
        r = dict(result or {})
        reasons = []

        fp = str(r.get("stable_parent_selection_fingerprint") or "")
        material = dict(r)
        material.pop("stable_parent_selection_fingerprint", None)

        if r.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("stable_parent_selection_fingerprint_missing")
        elif _sha(_canonical(material)) != fp:
            reasons.append("stable_parent_selection_fingerprint_mismatch")

        if len(str(r.get("selected_parent_sha") or "")) != 40:
            reasons.append("selected_parent_sha_required")
        if r.get("selected_classification") != "verified_stable":
            reasons.append("selected_parent_must_be_verified_stable")
        if r.get("selection_rule") != (
            "highest_completed_success_validation_then_run_then_sha"
        ):
            reasons.append("selection_rule_mismatch")

        for key in (
            "pending_candidates_are_skipped",
            "completed_non_success_candidates_are_skipped",
            "fallback_to_latest_verified_stable",
            "decision_advisory_only",
        ):
            if r.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "repository_action_performed",
            "branch_creation_performed",
            "promotion_performed",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
