from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json

class DistinctRecurrenceProofError(ValueError):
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

class DistinctRecurrenceProof:
    """
    Prove that a recurrence threshold is supported by genuinely distinct
    factual promotion outcomes represented by sealed v0.92 learning receipts.

    This component is declarative only. It does not execute, stage, push,
    merge, release, or promote.
    """

    @staticmethod
    def verify_receipt(receipt):
        r = dict(receipt or {})
        reasons = []

        expected = str(r.get("receipt_fingerprint") or "")
        material = dict(r)
        material.pop("receipt_fingerprint", None)

        if len(expected) != 64:
            reasons.append("receipt_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected:
            reasons.append("receipt_fingerprint_mismatch")

        for key in (
            "record_hash",
            "outcome_fingerprint",
            "distinct_recurrence_provenance_fingerprint",
            "learned_recipe_fingerprint",
        ):
            if len(str(r.get(key) or "")) != 64:
                reasons.append(key + "_required")

        if int(r.get("distinct_outcome_count") or 0) < 2:
            reasons.append("minimum_distinct_recurrence_required")

        if not isinstance(r.get("appended"), bool):
            reasons.append("appended_boolean_required")
        if not isinstance(r.get("duplicate"), bool):
            reasons.append("duplicate_boolean_required")
        if r.get("appended") is r.get("duplicate"):
            reasons.append("receipt_append_duplicate_state_invalid")

        for key in (
            "execution_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return tuple(dict.fromkeys(reasons))

    def build(
        self,
        receipts,
        *,
        learned_recipe_fingerprint,
        minimum_count=2,
        component_version,
    ):
        rows = [dict(x or {}) for x in (receipts or [])]
        reasons = []

        recipe_fp = str(learned_recipe_fingerprint or "")
        threshold = max(2, int(minimum_count))

        if len(recipe_fp) != 64:
            reasons.append("learned_recipe_fingerprint_required")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")
        if not rows:
            reasons.append("receipts_required")

        seen_receipts = set()
        unique_outcomes = {}
        provenance_values = set()

        for row in rows:
            for reason in self.verify_receipt(row):
                reasons.append(reason)

            receipt_fp = str(row.get("receipt_fingerprint") or "")
            if receipt_fp in seen_receipts:
                reasons.append("duplicate_receipt_fingerprint")
            seen_receipts.add(receipt_fp)

            if str(row.get("learned_recipe_fingerprint") or "") != recipe_fp:
                reasons.append("learned_recipe_lineage_mismatch")

            provenance = str(
                row.get("distinct_recurrence_provenance_fingerprint") or ""
            )
            provenance_values.add(provenance)

            outcome_fp = str(row.get("outcome_fingerprint") or "")
            identity = {
                "record_hash": str(row.get("record_hash") or ""),
                "learned_recipe_fingerprint":
                    str(row.get("learned_recipe_fingerprint") or ""),
                "distinct_recurrence_provenance_fingerprint": provenance,
            }

            if outcome_fp in unique_outcomes:
                if unique_outcomes[outcome_fp] != identity:
                    reasons.append("outcome_identity_conflict")
            else:
                unique_outcomes[outcome_fp] = identity

        if len(provenance_values) != 1:
            reasons.append("distinct_recurrence_provenance_mismatch")

        if len(unique_outcomes) < threshold:
            reasons.append("insufficient_unique_outcomes")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise DistinctRecurrenceProofError("|".join(reasons))

        proof = {
            "schema_version": 1,
            "component_version": str(component_version),
            "dedupe_contract": "outcome_fingerprint",
            "learned_recipe_fingerprint": recipe_fp,
            "minimum_count": threshold,
            "unique_outcome_count": len(unique_outcomes),
            "unique_outcome_fingerprints":
                sorted(unique_outcomes.keys()),
            "source_receipt_fingerprints":
                sorted(seen_receipts),
            "distinct_recurrence_provenance_fingerprint":
                next(iter(provenance_values)),
            "replayed_reports_count_as_new_evidence": False,
            "execution_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        proof["proof_fingerprint"] = _sha256(_canonical(proof))
        return proof

    @staticmethod
    def verify(proof):
        p = dict(proof or {})
        reasons = []

        expected = str(p.get("proof_fingerprint") or "")
        material = dict(p)
        material.pop("proof_fingerprint", None)

        if p.get("schema_version") != 1:
            reasons.append("schema_version")
        if p.get("dedupe_contract") != "outcome_fingerprint":
            reasons.append("dedupe_contract_required")
        if p.get("replayed_reports_count_as_new_evidence") is not False:
            reasons.append("replay_policy_must_be_false")
        if len(expected) != 64:
            reasons.append("proof_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected:
            reasons.append("proof_fingerprint_mismatch")

        unique = tuple(p.get("unique_outcome_fingerprints") or [])
        if len(unique) != len(set(unique)):
            reasons.append("duplicate_unique_outcome_fingerprint")
        if len(unique) != int(p.get("unique_outcome_count") or 0):
            reasons.append("unique_outcome_count_mismatch")
        if len(unique) < max(2, int(p.get("minimum_count") or 2)):
            reasons.append("insufficient_unique_outcomes")

        for key in (
            "learned_recipe_fingerprint",
            "distinct_recurrence_provenance_fingerprint",
        ):
            if len(str(p.get(key) or "")) != 64:
                reasons.append(key + "_required")

        for key in (
            "execution_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if p.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(
            not reasons,
            tuple(dict.fromkeys(reasons)),
        )
