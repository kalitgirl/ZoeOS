from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json

from .validation_learning_event import ValidationLearningEvent

class BoundedValidationLearningLedgerError(ValueError):
    pass

@dataclass(frozen=True)
class IngestReceipt:
    appended: bool
    duplicate: bool
    sequence: int
    dedupe_key: str
    learning_event_fingerprint: str
    ledger_size: int
    capacity: int
    receipt_fingerprint: str
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v):
    return hashlib.sha256(v).hexdigest()

class BoundedValidationLearningLedger:
    """
    Bounded, replay-safe memory for sealed v1.02 validation learning events.

    Safety choice: once capacity is reached, new unique events are rejected.
    Existing dedupe identities are never evicted, so a replay can never return
    later and be counted as fresh recurrence.
    """

    def __init__(self, *, capacity=128):
        capacity = int(capacity)
        if capacity < 2 or capacity > 4096:
            raise BoundedValidationLearningLedgerError(
                "capacity_must_be_between_2_and_4096"
            )
        self.capacity = capacity
        self._events = {}
        self._order = []

    def ingest(self, event):
        e = dict(event or {})
        verification = ValidationLearningEvent.verify(e)
        if not verification.ok:
            raise BoundedValidationLearningLedgerError(
                "|".join(verification.reasons)
            )

        key = str(e["dedupe_key"])
        fingerprint = str(e["learning_event_fingerprint"])

        if key in self._events:
            existing = self._events[key]
            if existing["learning_event_fingerprint"] != fingerprint:
                raise BoundedValidationLearningLedgerError(
                    "dedupe_identity_conflict"
                )
            sequence = self._order.index(key) + 1
            return self._receipt(
                appended=False,
                duplicate=True,
                sequence=sequence,
                key=key,
                fingerprint=fingerprint,
            )

        if len(self._events) >= self.capacity:
            raise BoundedValidationLearningLedgerError(
                "ledger_capacity_reached"
            )

        self._events[key] = e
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
            "learning_event_fingerprint": fingerprint,
            "ledger_size": len(self._events),
            "capacity": self.capacity,
        }
        material["receipt_fingerprint"] = _sha(_c(material))
        return IngestReceipt(**material)

    def summary(self):
        lessons = {}
        failed_tests = {}

        for key in self._order:
            e = self._events[key]
            lesson = str(e["lesson_key"])
            bucket = lessons.setdefault(
                lesson,
                {
                    "lesson_key": lesson,
                    "outcome": e["outcome"],
                    "distinct_event_count": 0,
                    "latest_next_safe_action":
                        e["next_safe_action"],
                },
            )
            bucket["distinct_event_count"] += 1
            bucket["latest_next_safe_action"] = e["next_safe_action"]

            for test_id in e.get("failed_test_ids") or []:
                failed_tests[test_id] = failed_tests.get(test_id, 0) + 1

        recurring = sorted(
            (
                dict(item)
                for item in lessons.values()
                if item["distinct_event_count"] >= 2
            ),
            key=lambda x: (
                -x["distinct_event_count"],
                x["lesson_key"],
            ),
        )

        result = {
            "schema_version": 1,
            "capacity": self.capacity,
            "unique_event_count": len(self._events),
            "remaining_capacity":
                self.capacity - len(self._events),
            "dedupe_contract": "dedupe_key",
            "eviction_policy": "none_fail_closed_at_capacity",
            "replays_increase_recurrence": False,
            "lessons": sorted(
                lessons.values(),
                key=lambda x: x["lesson_key"],
            ),
            "recurring_lessons": recurring,
            "failed_test_counts": dict(
                sorted(failed_tests.items())
            ),
            "next_safe_actions_are_advisory_only": True,
            "execution_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        result["summary_fingerprint"] = _sha(_c(result))
        return result

    def export_state(self):
        state = {
            "schema_version": 1,
            "capacity": self.capacity,
            "order": list(self._order),
            "events": [
                self._events[key] for key in self._order
            ],
            "execution_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        state["state_fingerprint"] = _sha(_c(state))
        return state

    @classmethod
    def restore(cls, state):
        s = dict(state or {})
        fp = str(s.get("state_fingerprint") or "")
        material = dict(s)
        material.pop("state_fingerprint", None)
        if len(fp) != 64 or _sha(_c(material)) != fp:
            raise BoundedValidationLearningLedgerError(
                "state_fingerprint_mismatch"
            )

        for key in (
            "execution_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if s.get(key) is not False:
                raise BoundedValidationLearningLedgerError(
                    key + "_must_be_false"
                )

        ledger = cls(capacity=int(s["capacity"]))
        for event in s.get("events") or []:
            ledger.ingest(event)

        if list(s.get("order") or []) != ledger._order:
            raise BoundedValidationLearningLedgerError(
                "state_order_mismatch"
            )
        return ledger
