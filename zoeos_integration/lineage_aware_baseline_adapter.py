from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib
import json

class LineageAwareBaselineAdapterError(ValueError):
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

class LineageAwareBaselineAdapter:
    """
    Turn one fingerprint-valid StableLineageLedger snapshot into a sealed,
    advisory baseline decision.

    Only stable lineage nodes are eligible. Failed candidates remain visible
    as learning evidence but are never selectable. No repository action is
    performed by this component.
    """

    @staticmethod
    def _verify_snapshot(snapshot):
        s = dict(snapshot or {})
        reasons = []

        fp = str(s.get("lineage_snapshot_fingerprint") or "")
        material = dict(s)
        material.pop("lineage_snapshot_fingerprint", None)

        if s.get("schema_version") != 1:
            reasons.append("lineage_schema_version")
        if len(fp) != 64:
            reasons.append("lineage_snapshot_fingerprint_missing")
        elif _sha(_canonical(material)) != fp:
            reasons.append("lineage_snapshot_fingerprint_mismatch")

        stable = list(s.get("stable_nodes") or [])
        failed = list(s.get("failed_candidates") or [])
        stable_shas = {str(x.get("sha") or "") for x in stable}
        failed_shas = {str(x.get("sha") or "") for x in failed}

        if stable_shas & failed_shas:
            reasons.append("stable_failed_overlap")
        if s.get("failed_candidates_are_learning_only") is not True:
            reasons.append("failed_learning_only_rule_required")
        if s.get("failed_candidates_are_parent_ineligible") is not True:
            reasons.append("failed_parent_ineligible_rule_required")

        for node in stable:
            if node.get("stable") is not True:
                reasons.append("stable_node_flag_required")
            if node.get("eligible_as_parent") is not True:
                reasons.append("stable_node_parent_eligibility_required")
            if node.get("status") != "completed":
                reasons.append("stable_node_must_be_completed")
            if node.get("conclusion") != "success":
                reasons.append("stable_node_must_be_success")

        for node in failed:
            if node.get("stable") is not False:
                reasons.append("failed_node_must_not_be_stable")
            if node.get("eligible_as_parent") is not False:
                reasons.append("failed_node_must_be_parent_ineligible")
            if node.get("learning_evidence") is not True:
                reasons.append("failed_node_learning_evidence_required")
            if node.get("conclusion") != "failure":
                reasons.append("failed_node_must_be_failure")

        return tuple(dict.fromkeys(reasons))

    def build(self, lineage_snapshot, *, component_version):
        s = dict(lineage_snapshot or {})
        reasons = list(self._verify_snapshot(s))

        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        stable = list(s.get("stable_nodes") or [])
        failed = list(s.get("failed_candidates") or [])

        if not stable:
            reasons.append("at_least_one_stable_node_required")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise LineageAwareBaselineAdapterError("|".join(reasons))

        selected = max(
            stable,
            key=lambda x: (
                int(x.get("validation_number") or 0),
                int(x.get("validation_run") or 0),
                str(x.get("sha") or ""),
            ),
        )

        selected_sha = str(selected.get("sha") or "")
        if selected_sha in {str(x.get("sha") or "") for x in failed}:
            raise LineageAwareBaselineAdapterError(
                "selected_parent_cannot_be_failed_candidate"
            )

        decision = {
            "schema_version": 1,
            "component_version": str(component_version),
            "source": "stable_lineage_ledger_snapshot",
            "lineage_snapshot_fingerprint":
                s["lineage_snapshot_fingerprint"],
            "selected_parent_sha": selected_sha,
            "selected_parent_version":
                str(selected.get("version") or ""),
            "selected_parent_validation_run":
                int(selected.get("validation_run") or 0),
            "selected_parent_validation_number":
                int(selected.get("validation_number") or 0),
            "stable_candidate_count": len(stable),
            "failed_learning_count": len(failed),
            "failed_candidate_shas":
                sorted(str(x.get("sha") or "") for x in failed),
            "selection_rule":
                "latest_completed_successful_stable_lineage_node",
            "failed_candidates_are_learning_only": True,
            "failed_candidates_are_parent_ineligible": True,
            "selection_advisory_only": True,
            "repository_action_performed": False,
            "execution_authority": False,
            "file_modification_authority": False,
            "branch_creation_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        decision["baseline_adapter_fingerprint"] = _sha(
            _canonical(decision)
        )
        return decision

    @staticmethod
    def verify(decision):
        d = dict(decision or {})
        reasons = []

        fp = str(d.get("baseline_adapter_fingerprint") or "")
        material = dict(d)
        material.pop("baseline_adapter_fingerprint", None)

        if d.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("baseline_adapter_fingerprint_missing")
        elif _sha(_canonical(material)) != fp:
            reasons.append("baseline_adapter_fingerprint_mismatch")

        if len(str(d.get("lineage_snapshot_fingerprint") or "")) != 64:
            reasons.append("lineage_snapshot_fingerprint_required")
        if len(str(d.get("selected_parent_sha") or "")) != 40:
            reasons.append("selected_parent_sha_required")
        if d.get("selection_rule") != (
            "latest_completed_successful_stable_lineage_node"
        ):
            reasons.append("selection_rule_mismatch")
        if d.get("selected_parent_sha") in set(
            d.get("failed_candidate_shas") or []
        ):
            reasons.append("selected_parent_cannot_be_failed_candidate")

        for key in (
            "failed_candidates_are_learning_only",
            "failed_candidates_are_parent_ineligible",
            "selection_advisory_only",
        ):
            if d.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "repository_action_performed",
            "execution_authority",
            "file_modification_authority",
            "branch_creation_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if d.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
