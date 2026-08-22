from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json

from .ci_investigation_result import CIInvestigationResult

class BoundedInvestigationLearningLedgerError(ValueError):
    pass

@dataclass(frozen=True)
class IngestReceipt:
    appended: bool
    duplicate: bool
    sequence: int
    dedupe_key: str
    investigation_result_fingerprint: str
    ledger_size: int
    capacity: int
    receipt_fingerprint: str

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

class BoundedInvestigationLearningLedger:
    """
    Bounded, replay-safe memory for sealed v1.13 CI investigation results.

    Existing dedupe identities are never auto-evicted. New unique results fail
    closed at capacity so replayed old facts can never later masquerade as new
    recurrence after eviction.
    """

    def __init__(self, *, capacity=128):
        capacity = int(capacity)
        if capacity < 2 or capacity > 4096:
            raise BoundedInvestigationLearningLedgerError(
                "capacity_must_be_between_2_and_4096"
            )
        self.capacity = capacity
        self._records = {}
        self._order = []

    def ingest(self, result):
        row = dict(result or {})
        verification = CIInvestigationResult.verify(row)
        if not verification.ok:
            raise BoundedInvestigationLearningLedgerError(
                "|".join(verification.reasons)
            )

        key = str(row["dedupe_key"])
        fingerprint = str(row["investigation_result_fingerprint"])

        if key in self._records:
            existing = self._records[key]
            if existing["investigation_result_fingerprint"] != fingerprint:
                raise BoundedInvestigationLearningLedgerError(
                    "dedupe_identity_conflict"
                )
            return self._receipt(
                appended=False,
                duplicate=True,
                sequence=self._order.index(key) + 1,
                key=key,
                fingerprint=fingerprint,
            )

        if len(self._records) >= self.capacity:
            raise BoundedInvestigationLearningLedgerError(
                "ledger_capacity_reached"
            )

        self._records[key] = row
        self._order.append(key)
        return self._receipt(
            appended=True,
            duplicate=False,
            sequence=len(self._order),
            key=key,
            fingerprint=fingerprint,
        )

    def _receipt(self, *, appended, duplicate, sequence, key, fingerprint):
        material = {
            "appended": bool(appended),
            "duplicate": bool(duplicate),
            "sequence": int(sequence),
            "dedupe_key": key,
            "investigation_result_fingerprint": fingerprint,
            "ledger_size": len(self._records),
            "capacity": self.capacity,
        }
        material["receipt_fingerprint"] = _sha256(_canonical(material))
        return IngestReceipt(**material)

    def summary(self, *, recurrence_threshold=2):
        threshold = max(2, int(recurrence_threshold))
        finding_patterns = {}
        overall_counts = {}

        for key in self._order:
            row = self._records[key]
            overall = str(row["overall_finding"])
            overall_counts[overall] = overall_counts.get(overall, 0) + 1

            for finding in row.get("findings") or []:
                if finding.get("status") != "confirmed":
                    continue

                pattern_key = str(finding["finding_id"])
                bucket = finding_patterns.setdefault(
                    pattern_key,
                    {
                        "finding_id": pattern_key,
                        "distinct_result_count": 0,
                        "investigation_ids": set(),
                        "plan_fingerprints": set(),
                        "latest_evidence": "",
                    },
                )
                bucket["distinct_result_count"] += 1
                bucket["investigation_ids"].add(
                    str(row.get("investigation_id") or "")
                )
                bucket["plan_fingerprints"].add(
                    str(row["investigation_plan_fingerprint"])
                )
                bucket["latest_evidence"] = str(
                    finding.get("evidence") or ""
                )

        normalized = []
        for bucket in finding_patterns.values():
            normalized.append({
                "finding_id": bucket["finding_id"],
                "distinct_result_count": bucket["distinct_result_count"],
                "investigation_ids": sorted(bucket["investigation_ids"]),
                "plan_fingerprints": sorted(bucket["plan_fingerprints"]),
                "latest_evidence": bucket["latest_evidence"],
            })

        recurring = sorted(
            (
                dict(item)
                for item in normalized
                if item["distinct_result_count"] >= threshold
            ),
            key=lambda x: (
                -x["distinct_result_count"],
                x["finding_id"],
            ),
        )

        summary = {
            "schema_version": 1,
            "capacity": self.capacity,
            "unique_result_count": len(self._records),
            "remaining_capacity": self.capacity - len(self._records),
            "dedupe_contract": "dedupe_key",
            "eviction_policy": "none_fail_closed_at_capacity",
            "replays_increase_recurrence": False,
            "recurrence_threshold": threshold,
            "overall_finding_counts": dict(sorted(overall_counts.items())),
            "confirmed_finding_patterns": sorted(
                normalized,
                key=lambda x: x["finding_id"],
            ),
            "recurring_confirmed_findings": recurring,
            "next_safe_actions_are_advisory_only": True,
            "commands_executed_by_component": False,
            "files_modified_by_component": False,
            "github_writes_performed_by_component": False,
            "execution_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        summary["summary_fingerprint"] = _sha256(_canonical(summary))
        return summary

    def export_state(self):
        state = {
            "schema_version": 1,
            "capacity": self.capacity,
            "order": list(self._order),
            "records": [self._records[key] for key in self._order],
            "commands_executed_by_component": False,
            "files_modified_by_component": False,
            "github_writes_performed_by_component": False,
            "execution_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        state["state_fingerprint"] = _sha256(_canonical(state))
        return state

    @classmethod
    def restore(cls, state):
        data = dict(state or {})
        fingerprint = str(data.get("state_fingerprint") or "")
        material = dict(data)
        material.pop("state_fingerprint", None)

        if (
            len(fingerprint) != 64
            or _sha256(_canonical(material)) != fingerprint
        ):
            raise BoundedInvestigationLearningLedgerError(
                "state_fingerprint_mismatch"
            )

        for key in (
            "commands_executed_by_component",
            "files_modified_by_component",
            "github_writes_performed_by_component",
            "execution_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if data.get(key) is not False:
                raise BoundedInvestigationLearningLedgerError(
                    key + "_must_be_false"
                )

        ledger = cls(capacity=int(data["capacity"]))
        for record in data.get("records") or []:
            ledger.ingest(record)

        if list(data.get("order") or []) != ledger._order:
            raise BoundedInvestigationLearningLedgerError(
                "state_order_mismatch"
            )

        return ledger
