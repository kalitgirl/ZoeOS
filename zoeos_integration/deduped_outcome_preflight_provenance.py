from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json

GENESIS_HASH = "GENESIS"

class DedupedOutcomePreflightProvenanceError(ValueError):
    pass

@dataclass(frozen=True)
class DedupedOutcomePreflightProvenanceVerification:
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

class DedupedOutcomePreflightProvenance:
    """
    Seal why a v0.82 reviewed regression preflight was selected.

    The seal proves that:
      * the source learning history is a valid append-only SHA-256 chain;
      * at least two distinct factual outcome_fingerprints match the exact
        learned recipe and failure key;
      * the planner recommendation is the reviewed deduplicated binding;
      * the sealed recipe scope/tests match the resulting preflight plan.

    Metadata only. No execution, staging, push, merge, release, or promotion.
    """

    @staticmethod
    def _safe_rel(value):
        path = Path(str(value))
        if path.is_absolute() or ".." in path.parts:
            raise DedupedOutcomePreflightProvenanceError(
                "provenance_path_escape"
            )
        rel = path.as_posix()
        if not rel or rel == ".":
            raise DedupedOutcomePreflightProvenanceError(
                "provenance_path_invalid"
            )
        return rel

    @staticmethod
    def _verify_learning_chain(records):
        previous = GENESIS_HASH
        expected_sequence = 1
        seen_outcomes = set()

        for record in records:
            row = dict(record or {})

            if row.get("schema_version") != 1:
                raise DedupedOutcomePreflightProvenanceError(
                    "learning_schema_version"
                )
            if row.get("sequence") != expected_sequence:
                raise DedupedOutcomePreflightProvenanceError(
                    "learning_sequence_mismatch"
                )
            if row.get("previous_hash") != previous:
                raise DedupedOutcomePreflightProvenanceError(
                    "learning_previous_hash_mismatch"
                )

            outcome_fp = str(row.get("outcome_fingerprint") or "")
            if len(outcome_fp) != 64:
                raise DedupedOutcomePreflightProvenanceError(
                    "learning_outcome_fingerprint_required"
                )
            if outcome_fp in seen_outcomes:
                raise DedupedOutcomePreflightProvenanceError(
                    "learning_duplicate_outcome_fingerprint"
                )
            seen_outcomes.add(outcome_fp)

            record_hash = str(row.get("record_hash") or "")
            if len(record_hash) != 64:
                raise DedupedOutcomePreflightProvenanceError(
                    "learning_record_hash_required"
                )

            material = dict(row)
            material.pop("record_hash", None)
            if _sha256(_canonical(material)) != record_hash:
                raise DedupedOutcomePreflightProvenanceError(
                    "learning_record_hash_mismatch"
                )

            previous = record_hash
            expected_sequence += 1

        return previous, seen_outcomes

    @staticmethod
    def _recipe_fingerprint(recipe):
        recipe = dict(recipe or {})
        material = {
            "proposal_id": str(recipe.get("proposal_id") or ""),
            "touched_files": sorted(dict.fromkeys(
                DedupedOutcomePreflightProvenance._safe_rel(x)
                for x in (recipe.get("touched_files") or [])
            )),
            "required_tests": sorted(dict.fromkeys(
                str(x).strip()
                for x in (recipe.get("required_tests") or [])
                if str(x).strip()
            )),
        }
        return _sha256(_canonical(material))

    def build(
        self,
        prepared,
        learning_records,
        *,
        component_version,
        min_distinct_outcomes=2,
    ):
        data = dict(prepared or {})
        records = [dict(x or {}) for x in (learning_records or [])]
        reasons = []

        threshold = max(2, int(min_distinct_outcomes))

        if data.get("deduped_outcome_recipe_preflight") is not True:
            reasons.append("deduped_outcome_recipe_preflight_required")
        if data.get("dedupe_contract") != "outcome_fingerprint":
            reasons.append("outcome_fingerprint_dedupe_contract_required")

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

        original_id = str(data.get("original_learned_proposal_id") or "")
        recipe_fp = str(data.get("learned_recipe_fingerprint") or "")
        failure_key = str(data.get("learned_failure_key") or "")

        if not original_id:
            reasons.append("original_learned_proposal_id_required")
        if len(recipe_fp) != 64:
            reasons.append("learned_recipe_fingerprint_required")
        if not failure_key:
            reasons.append("learned_failure_key_required")

        if (
            proposal.get("source")
            != "verified_deduped_outcome_learning_reviewed_binding"
        ):
            reasons.append("reviewed_deduped_binding_source_required")
        if (
            proposal.get("reviewed_deduped_outcome_binding_applied")
            is not True
        ):
            reasons.append("reviewed_deduped_binding_marker_required")
        if proposal.get("dedupe_contract") != "outcome_fingerprint":
            reasons.append("proposal_dedupe_contract_required")
        if proposal.get("executable") is True:
            reasons.append("proposal_must_remain_advisory")

        if (
            str(proposal.get("original_learned_proposal_id") or "")
            != original_id
        ):
            reasons.append("learned_proposal_lineage_mismatch")
        if (
            str(
                proposal.get(
                    "reviewed_deduped_outcome_binding_recipe_fingerprint"
                ) or ""
            )
            != recipe_fp
        ):
            reasons.append("learned_recipe_lineage_mismatch")
        if (
            str(
                proposal.get(
                    "reviewed_deduped_outcome_binding_failure_key"
                ) or ""
            )
            != failure_key
        ):
            reasons.append("learned_failure_lineage_mismatch")

        sealed_id = str(recipe.get("proposal_id") or "")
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

        snapshot_fp = str(report.get("snapshot_fingerprint") or "")
        plan_fp = str(report.get("plan_fingerprint") or "")
        if len(snapshot_fp) != 64:
            reasons.append("snapshot_fingerprint_required")
        if len(plan_fp) != 64:
            reasons.append("plan_fingerprint_required")

        if not records:
            reasons.append("learning_records_required")

        try:
            ledger_tip_hash, _ = self._verify_learning_chain(records)
        except DedupedOutcomePreflightProvenanceError as exc:
            reasons.append(str(exc))
            ledger_tip_hash = None

        matching = []
        if records:
            for row in records:
                if (
                    row.get("outcome") == "failed"
                    and row.get("learned_recipe_fingerprint") == recipe_fp
                    and failure_key in (row.get("failed_checks") or [])
                ):
                    matching.append(row)

        source_outcome_fingerprints = tuple(sorted(
            str(row.get("outcome_fingerprint") or "")
            for row in matching
        ))
        source_record_hashes = tuple(
            str(row.get("record_hash") or "")
            for row in sorted(
                matching,
                key=lambda row: int(row.get("sequence") or 0),
            )
        )

        if len(source_outcome_fingerprints) < threshold:
            reasons.append("insufficient_distinct_factual_recurrence")

        if not str(component_version or ""):
            reasons.append("component_version_required")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise DedupedOutcomePreflightProvenanceError(
                "|".join(reasons)
            )

        record = {
            "schema_version": 1,
            "component_version": str(component_version),
            "dedupe_contract": "outcome_fingerprint",
            "minimum_distinct_outcomes": threshold,
            "distinct_outcome_count": len(source_outcome_fingerprints),
            "source_outcome_fingerprints":
                list(source_outcome_fingerprints),
            "source_learning_record_hashes":
                list(source_record_hashes),
            "learning_ledger_tip_hash": ledger_tip_hash,
            "original_learned_proposal_id": original_id,
            "learned_recipe_fingerprint": recipe_fp,
            "learned_failure_key": failure_key,
            "sealed_recipe_proposal_id": sealed_id,
            "sealed_recipe_fingerprint":
                self._recipe_fingerprint(recipe),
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
        if row.get("dedupe_contract") != "outcome_fingerprint":
            reasons.append("dedupe_contract")
        if len(expected) != 64:
            reasons.append("provenance_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected:
            reasons.append("provenance_fingerprint_mismatch")

        source = tuple(row.get("source_outcome_fingerprints") or [])
        if len(source) != len(set(source)):
            reasons.append("duplicate_source_outcome_fingerprint")
        if len(source) < max(
            2,
            int(row.get("minimum_distinct_outcomes") or 2),
        ):
            reasons.append("insufficient_distinct_factual_recurrence")

        for value in source:
            if len(str(value or "")) != 64:
                reasons.append("source_outcome_fingerprint_invalid")

        for key in (
            "learning_ledger_tip_hash",
            "learned_recipe_fingerprint",
            "sealed_recipe_fingerprint",
            "snapshot_fingerprint",
            "plan_fingerprint",
        ):
            if len(str(row.get(key) or "")) != 64:
                reasons.append(key + "_required")

        for key in (
            "execution_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if row.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return DedupedOutcomePreflightProvenanceVerification(
            not reasons,
            tuple(dict.fromkeys(reasons)),
        )
