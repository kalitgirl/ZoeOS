from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json

class ProofBoundPreflightProvenanceError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class ProofBoundPreflightProvenance:
    """
    Seal provenance for a v0.96 proof-bound reviewed-recipe preflight.

    The record binds the exact recurrence proof, distinct-recurrence
    provenance, learned recipe identity, sealed recipe scope/tests,
    preflight snapshot/plan, and readiness result.

    Metadata only. No execution, staging, push, merge, release, or promotion.
    """

    @staticmethod
    def _safe_rel(value):
        path = Path(str(value))
        if path.is_absolute() or ".." in path.parts:
            raise ProofBoundPreflightProvenanceError(
                "provenance_path_escape"
            )
        rel = path.as_posix()
        if not rel or rel == ".":
            raise ProofBoundPreflightProvenanceError(
                "provenance_path_invalid"
            )
        return rel

    @staticmethod
    def _recipe_fingerprint(recipe):
        row = dict(recipe or {})
        material = {
            "proposal_id": str(row.get("proposal_id") or ""),
            "touched_files": sorted(dict.fromkeys(
                ProofBoundPreflightProvenance._safe_rel(x)
                for x in (row.get("touched_files") or [])
            )),
            "required_tests": sorted(dict.fromkeys(
                str(x).strip()
                for x in (row.get("required_tests") or [])
                if str(x).strip()
            )),
        }
        return _sha256(_canonical(material))

    def build(self, prepared, *, component_version):
        data = dict(prepared or {})
        reasons = []

        if data.get("proof_bound_recipe_preflight") is not True:
            reasons.append("proof_bound_recipe_preflight_required")

        for key in (
            "distinct_recurrence_proof_fingerprint",
            "distinct_recurrence_provenance_fingerprint",
            "learned_recipe_fingerprint",
        ):
            if len(str(data.get(key) or "")) != 64:
                reasons.append(key + "_required")

        unique_count = int(
            data.get("distinct_recurrence_unique_outcome_count") or 0
        )
        if unique_count < 2:
            reasons.append("minimum_distinct_recurrence_required")

        for key in (
            "execution_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if data.get(key) is not False:
                reasons.append(key + "_must_be_false")

        planner = dict(data.get("planner") or {})
        proposal = dict(planner.get("recommended") or {})
        recipe = dict(data.get("recipe") or {})
        preflight = dict(data.get("preflight") or {})
        plan = dict(preflight.get("plan") or {})
        report = dict(preflight.get("report") or {})

        if (
            proposal.get("source")
            != "verified_deduped_outcome_learning_reviewed_binding"
        ):
            reasons.append("reviewed_binding_source_required")
        if proposal.get("proof_bound_reviewed_recipe_binding") is not True:
            reasons.append("proof_bound_reviewed_recipe_binding_required")
        if (
            proposal.get("distinct_recurrence_proof_bound_to_reviewed_recipe")
            is not True
        ):
            reasons.append("proof_bound_to_reviewed_recipe_required")

        if (
            str(proposal.get("distinct_recurrence_proof_fingerprint") or "")
            != str(data.get("distinct_recurrence_proof_fingerprint") or "")
        ):
            reasons.append("proof_fingerprint_handoff_mismatch")
        if (
            str(proposal.get("distinct_recurrence_provenance_fingerprint") or "")
            != str(data.get("distinct_recurrence_provenance_fingerprint") or "")
        ):
            reasons.append("recurrence_provenance_handoff_mismatch")
        if (
            str(proposal.get("learned_recipe_fingerprint") or "")
            != str(data.get("learned_recipe_fingerprint") or "")
        ):
            reasons.append("learned_recipe_handoff_mismatch")
        if (
            int(proposal.get("distinct_recurrence_unique_outcome_count") or 0)
            != unique_count
        ):
            reasons.append("unique_outcome_count_handoff_mismatch")

        sealed_id = str(recipe.get("proposal_id") or "")
        if not sealed_id:
            reasons.append("sealed_recipe_proposal_id_required")
        if str(proposal.get("proposal_id") or "") != sealed_id:
            reasons.append("proposal_recipe_id_mismatch")
        if str(plan.get("proposal_id") or "") != sealed_id:
            reasons.append("plan_recipe_id_mismatch")

        recipe_files = tuple(sorted(dict.fromkeys(
            self._safe_rel(x)
            for x in (recipe.get("touched_files") or [])
        )))
        plan_files = tuple(sorted(dict.fromkeys(
            self._safe_rel(x)
            for x in (plan.get("touched_files") or [])
        )))
        if not recipe_files:
            reasons.append("recipe_files_required")
        if recipe_files != plan_files:
            reasons.append("recipe_plan_files_mismatch")

        recipe_tests = tuple(sorted(dict.fromkeys(
            str(x).strip()
            for x in (recipe.get("required_tests") or [])
            if str(x).strip()
        )))
        plan_tests = tuple(sorted(dict.fromkeys(
            str(x).strip()
            for x in (plan.get("required_tests") or [])
            if str(x).strip()
        )))
        if not recipe_tests:
            reasons.append("recipe_tests_required")
        if recipe_tests != plan_tests:
            reasons.append("recipe_plan_tests_mismatch")

        catalog_fp = str(data.get("catalog_fingerprint") or "")
        snapshot_fp = str(report.get("snapshot_fingerprint") or "")
        plan_fp = str(report.get("plan_fingerprint") or "")

        if len(catalog_fp) != 64:
            reasons.append("catalog_fingerprint_required")
        if len(snapshot_fp) != 64:
            reasons.append("snapshot_fingerprint_required")
        if len(plan_fp) != 64:
            reasons.append("plan_fingerprint_required")

        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise ProofBoundPreflightProvenanceError("|".join(reasons))

        record = {
            "schema_version": 1,
            "component_version": str(component_version),
            "proof_bound_recipe_preflight": True,
            "distinct_recurrence_proof_fingerprint":
                data["distinct_recurrence_proof_fingerprint"],
            "distinct_recurrence_provenance_fingerprint":
                data["distinct_recurrence_provenance_fingerprint"],
            "distinct_recurrence_unique_outcome_count": unique_count,
            "learned_recipe_fingerprint":
                data["learned_recipe_fingerprint"],
            "sealed_recipe_proposal_id": sealed_id,
            "sealed_recipe_fingerprint":
                self._recipe_fingerprint(recipe),
            "catalog_fingerprint": catalog_fp,
            "snapshot_fingerprint": snapshot_fp,
            "plan_fingerprint": plan_fp,
            "touched_files": list(recipe_files),
            "required_tests": list(recipe_tests),
            "preflight_ready_to_stage":
                bool(report.get("ready_to_stage")),
            "execution_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        record["provenance_fingerprint"] = _sha256(
            _canonical(record)
        )
        return record

    @staticmethod
    def verify(record):
        row = dict(record or {})
        reasons = []

        expected = str(row.get("provenance_fingerprint") or "")
        material = dict(row)
        material.pop("provenance_fingerprint", None)

        if row.get("schema_version") != 1:
            reasons.append("schema_version")
        if row.get("proof_bound_recipe_preflight") is not True:
            reasons.append("proof_bound_recipe_preflight_required")
        if len(expected) != 64:
            reasons.append("provenance_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected:
            reasons.append("provenance_fingerprint_mismatch")

        for key in (
            "distinct_recurrence_proof_fingerprint",
            "distinct_recurrence_provenance_fingerprint",
            "learned_recipe_fingerprint",
            "sealed_recipe_fingerprint",
            "catalog_fingerprint",
            "snapshot_fingerprint",
            "plan_fingerprint",
        ):
            if len(str(row.get(key) or "")) != 64:
                reasons.append(key + "_required")

        if int(
            row.get("distinct_recurrence_unique_outcome_count") or 0
        ) < 2:
            reasons.append("minimum_distinct_recurrence_required")

        for key in (
            "execution_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if row.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(
            not reasons,
            tuple(dict.fromkeys(reasons)),
        )
