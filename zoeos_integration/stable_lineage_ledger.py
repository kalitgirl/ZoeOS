from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class StableLineageLedgerError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class StableLineageLedger:
    """
    Replay-safe in-memory ledger of verified stable ZoeOS artifacts and failed
    candidate evidence.

    A stable node may be appended only from a completed successful validation
    fact. Failed candidates are stored separately as learning evidence and can
    never become stable nodes through this component.
    """

    def __init__(self, *, capacity=128):
        capacity = int(capacity)
        if capacity < 2 or capacity > 4096:
            raise StableLineageLedgerError("capacity_must_be_between_2_and_4096")
        self.capacity = capacity
        self._stable = {}
        self._failed = {}

    @staticmethod
    def _validate_sha(value, label):
        text = str(value or "").strip()
        if len(text) != 40:
            raise StableLineageLedgerError(label + "_required")
        return text

    def record_stable(
        self,
        *,
        sha,
        version,
        validation_run,
        validation_number,
        status,
        conclusion,
        parent_sha="",
    ):
        node_sha = self._validate_sha(sha, "sha")
        parent = str(parent_sha or "").strip()
        if parent:
            self._validate_sha(parent, "parent_sha")
            if parent == node_sha:
                raise StableLineageLedgerError("parent_must_differ_from_node")
            if parent not in self._stable:
                raise StableLineageLedgerError("parent_must_already_be_stable")

        if str(status) != "completed":
            raise StableLineageLedgerError("stable_status_must_be_completed")
        if str(conclusion) != "success":
            raise StableLineageLedgerError("stable_conclusion_must_be_success")
        run = int(validation_run or 0)
        number = int(validation_number or 0)
        if run <= 0:
            raise StableLineageLedgerError("validation_run_required")
        if number <= 0:
            raise StableLineageLedgerError("validation_number_required")
        ver = str(version or "").strip()
        if not ver:
            raise StableLineageLedgerError("version_required")
        if node_sha in self._failed:
            raise StableLineageLedgerError("failed_candidate_cannot_be_promoted_here")

        identity = {
            "sha": node_sha,
            "version": ver,
            "validation_run": run,
            "validation_number": number,
            "parent_sha": parent,
        }
        fingerprint = _sha(_canonical(identity))

        existing = self._stable.get(node_sha)
        if existing:
            if existing["stable_node_fingerprint"] != fingerprint:
                raise StableLineageLedgerError("stable_identity_conflict")
            return {"appended": False, "duplicate": True, **existing}

        if len(self._stable) + len(self._failed) >= self.capacity:
            raise StableLineageLedgerError("ledger_capacity_reached")

        node = {
            **identity,
            "status": "completed",
            "conclusion": "success",
            "stable": True,
            "eligible_as_parent": True,
            "stable_node_fingerprint": fingerprint,
        }
        self._stable[node_sha] = node
        return {"appended": True, "duplicate": False, **node}

    def record_failed(
        self,
        *,
        sha,
        validation_run,
        validation_number,
        failed_step,
        stable_parent_sha,
    ):
        child = self._validate_sha(sha, "failed_sha")
        parent = self._validate_sha(stable_parent_sha, "stable_parent_sha")
        if parent not in self._stable:
            raise StableLineageLedgerError("stable_parent_must_already_be_stable")
        if child in self._stable:
            raise StableLineageLedgerError("stable_node_cannot_be_failed_candidate")

        run = int(validation_run or 0)
        number = int(validation_number or 0)
        step = str(failed_step or "").strip()
        if run <= 0:
            raise StableLineageLedgerError("failed_validation_run_required")
        if number <= 0:
            raise StableLineageLedgerError("failed_validation_number_required")
        if not step:
            raise StableLineageLedgerError("failed_step_required")

        identity = {
            "sha": child,
            "validation_run": run,
            "validation_number": number,
            "failed_step": step,
            "stable_parent_sha": parent,
        }
        fingerprint = _sha(_canonical(identity))

        existing = self._failed.get(child)
        if existing:
            if existing["failed_node_fingerprint"] != fingerprint:
                raise StableLineageLedgerError("failed_identity_conflict")
            return {"appended": False, "duplicate": True, **existing}

        if len(self._stable) + len(self._failed) >= self.capacity:
            raise StableLineageLedgerError("ledger_capacity_reached")

        node = {
            **identity,
            "conclusion": "failure",
            "stable": False,
            "eligible_as_parent": False,
            "learning_evidence": True,
            "failed_node_fingerprint": fingerprint,
        }
        self._failed[child] = node
        return {"appended": True, "duplicate": False, **node}

    def snapshot(self):
        stable = sorted(
            self._stable.values(),
            key=lambda x: (x["validation_number"], x["validation_run"], x["sha"]),
        )
        failed = sorted(
            self._failed.values(),
            key=lambda x: (x["validation_number"], x["validation_run"], x["sha"]),
        )
        latest = stable[-1] if stable else None

        snapshot = {
            "schema_version": 1,
            "capacity": self.capacity,
            "stable_count": len(stable),
            "failed_count": len(failed),
            "stable_nodes": stable,
            "failed_candidates": failed,
            "latest_verified_stable_sha": latest["sha"] if latest else "",
            "latest_verified_stable_version": latest["version"] if latest else "",
            "failed_candidates_are_learning_only": True,
            "failed_candidates_are_parent_ineligible": True,
            "execution_authority": False,
            "file_modification_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        snapshot["lineage_snapshot_fingerprint"] = _sha(_canonical(snapshot))
        return snapshot

    @staticmethod
    def verify_snapshot(snapshot):
        s = dict(snapshot or {})
        reasons = []
        fp = str(s.get("lineage_snapshot_fingerprint") or "")
        material = dict(s)
        material.pop("lineage_snapshot_fingerprint", None)

        if s.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("lineage_snapshot_fingerprint_missing")
        elif _sha(_canonical(material)) != fp:
            reasons.append("lineage_snapshot_fingerprint_mismatch")

        stable = list(s.get("stable_nodes") or [])
        failed = list(s.get("failed_candidates") or [])
        stable_shas = {x.get("sha") for x in stable}
        failed_shas = {x.get("sha") for x in failed}
        if stable_shas & failed_shas:
            reasons.append("stable_failed_overlap")

        for node in stable:
            if node.get("stable") is not True or node.get("eligible_as_parent") is not True:
                reasons.append("invalid_stable_node")
            if node.get("conclusion") != "success":
                reasons.append("stable_node_must_be_success")

        for node in failed:
            if node.get("stable") is not False or node.get("eligible_as_parent") is not False:
                reasons.append("invalid_failed_node")
            if node.get("conclusion") != "failure":
                reasons.append("failed_node_must_be_failure")
            if node.get("learning_evidence") is not True:
                reasons.append("failed_node_learning_rule_required")

        if s.get("failed_candidates_are_learning_only") is not True:
            reasons.append("failed_learning_only_rule_required")
        if s.get("failed_candidates_are_parent_ineligible") is not True:
            reasons.append("failed_parent_ineligible_rule_required")

        for key in (
            "execution_authority",
            "file_modification_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if s.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
