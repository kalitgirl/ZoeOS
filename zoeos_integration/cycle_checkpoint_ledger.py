from __future__ import annotations
import hashlib
import json


class CycleCheckpointLedgerError(ValueError):
    pass


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _fingerprint(value):
    return hashlib.sha256(_canonical(value)).hexdigest()


class CycleCheckpointLedger:
    """Create and verify immutable checkpoints for a ZoeOS self-improvement cycle."""

    @staticmethod
    def verify_cycle_plan(plan):
        value = dict(plan or {})
        fp = str(value.get("self_improvement_cycle_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("self_improvement_cycle_fingerprint", None)
        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_self_improvement_cycle_plan":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("planning_only") is not True:
            return False
        stages = list(value.get("stages") or [])
        if value.get("stage_count") != len(stages) or not stages:
            return False
        if [s.get("order") for s in stages] != list(range(1, len(stages) + 1)):
            return False
        if any(s.get("mutates_project") is not False for s in stages):
            return False
        return True

    def start(self, plan, *, component_version):
        if not self.verify_cycle_plan(plan):
            raise CycleCheckpointLedgerError("cycle_plan_not_verified")
        version = str(component_version or "").strip()
        if not version:
            raise CycleCheckpointLedgerError("component_version_required")
        ledger = {
            "schema_version": 1, "component_version": version,
            "record_kind": "zoeos_self_improvement_cycle_ledger",
            "source_cycle_fingerprint": plan["self_improvement_cycle_fingerprint"],
            "stage_count": plan["stage_count"], "checkpoints": [],
            "completed_stage_count": 0, "next_stage_order": 1, "ledger_only": True,
            "execution_authorized": False, "repository_mutation_authorized": False,
            "network_authorized": False, "push_authorized": False,
            "merge_authorized": False, "release_authorized": False,
            "promotion_authorized": False,
        }
        ledger["cycle_ledger_fingerprint"] = _fingerprint(ledger)
        return ledger

    def record(self, ledger, *, stage_order, stage_name, result_fingerprint, success):
        if not self.verify(ledger):
            raise CycleCheckpointLedgerError("ledger_not_verified")
        expected = int(ledger["next_stage_order"])
        if int(stage_order) != expected:
            raise CycleCheckpointLedgerError("out_of_order_checkpoint")
        if len(str(result_fingerprint or "")) != 64:
            raise CycleCheckpointLedgerError("result_fingerprint_required")
        updated = dict(ledger)
        updated.pop("cycle_ledger_fingerprint", None)
        checkpoints = list(updated["checkpoints"])
        checkpoints.append({"stage_order": expected, "stage_name": str(stage_name).strip(),
                            "result_fingerprint": result_fingerprint, "success": success is True})
        updated["checkpoints"] = checkpoints
        updated["completed_stage_count"] = len(checkpoints)
        updated["next_stage_order"] = expected + 1 if success is True and expected < updated["stage_count"] else None
        updated["cycle_stopped"] = success is not True
        updated["cycle_complete"] = success is True and expected == updated["stage_count"]
        updated["cycle_ledger_fingerprint"] = _fingerprint(updated)
        return updated

    @staticmethod
    def verify(ledger):
        value = dict(ledger or {})
        fp = str(value.get("cycle_ledger_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("cycle_ledger_fingerprint", None)
        if value.get("schema_version") != 1 or value.get("record_kind") != "zoeos_self_improvement_cycle_ledger":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        checkpoints = list(value.get("checkpoints") or [])
        if value.get("completed_stage_count") != len(checkpoints):
            return False
        if [c.get("stage_order") for c in checkpoints] != list(range(1, len(checkpoints) + 1)):
            return False
        if any(len(str(c.get("result_fingerprint") or "")) != 64 for c in checkpoints):
            return False
        return all(value.get(k) is False for k in (
            "execution_authorized", "repository_mutation_authorized", "network_authorized",
            "push_authorized", "merge_authorized", "release_authorized", "promotion_authorized"))
