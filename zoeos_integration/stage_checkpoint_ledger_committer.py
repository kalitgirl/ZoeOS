from __future__ import annotations

import hashlib
import json

from .cycle_checkpoint_ledger import CycleCheckpointLedger, CycleCheckpointLedgerError


class StageCheckpointLedgerCommitterError(ValueError):
    pass


def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _fingerprint(value):
    return hashlib.sha256(_canonical(value)).hexdigest()


class StageCheckpointLedgerCommitter:
    """
    Atomically validate a StageResultCheckpointAdapter payload against the exact
    current cycle ledger and return the next immutable ledger state.
    """

    AUTHORITY_FIELDS = (
        "execution_authorized",
        "repository_mutation_authorized",
        "network_authorized",
        "project_command_authorized",
        "push_authorized",
        "merge_authorized",
        "release_authorized",
        "promotion_authorized",
    )

    @classmethod
    def verify_checkpoint(cls, checkpoint):
        value = dict(checkpoint or {})
        fp = str(value.get("stage_result_checkpoint_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("stage_result_checkpoint_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_cycle_stage_result_checkpoint":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("checkpoint_adapter_only") is not True:
            return False
        if not isinstance(value.get("stage_order"), int) or value["stage_order"] < 1:
            return False
        if not str(value.get("stage_name") or "").strip():
            return False
        if len(str(value.get("result_fingerprint") or "")) != 64:
            return False
        if len(str(value.get("source_cycle_ledger_fingerprint") or "")) != 64:
            return False
        if len(str(value.get("source_cycle_plan_fingerprint") or "")) != 64:
            return False

        success = value.get("success") is True
        ledger_record = dict(value.get("ledger_record") or {})
        if ledger_record != {
            "stage_order": value["stage_order"],
            "stage_name": value["stage_name"],
            "result_fingerprint": value["result_fingerprint"],
            "success": success,
        }:
            return False

        expected_action = (
            "record_checkpoint_and_continue_validation"
            if success
            else "record_checkpoint_and_stop_cycle"
        )
        if value.get("required_next_action") != expected_action:
            return False

        return all(
            value.get(field) is False
            for field in cls.AUTHORITY_FIELDS
        )

    def commit(self, ledger, checkpoint, *, component_version):
        if not CycleCheckpointLedger.verify(ledger):
            raise StageCheckpointLedgerCommitterError("cycle_ledger_not_verified")
        if not self.verify_checkpoint(checkpoint):
            raise StageCheckpointLedgerCommitterError("stage_checkpoint_not_verified")

        version = str(component_version or "").strip()
        if not version:
            raise StageCheckpointLedgerCommitterError("component_version_required")

        if checkpoint["source_cycle_ledger_fingerprint"] != ledger["cycle_ledger_fingerprint"]:
            raise StageCheckpointLedgerCommitterError("checkpoint_ledger_fingerprint_mismatch")
        if checkpoint["source_cycle_plan_fingerprint"] != ledger["source_cycle_fingerprint"]:
            raise StageCheckpointLedgerCommitterError("checkpoint_cycle_plan_mismatch")
        if ledger.get("next_stage_order") is None:
            raise StageCheckpointLedgerCommitterError("cycle_not_advanceable")
        if int(checkpoint["stage_order"]) != int(ledger["next_stage_order"]):
            raise StageCheckpointLedgerCommitterError("checkpoint_stage_order_mismatch")

        try:
            updated = CycleCheckpointLedger().record(
                ledger,
                stage_order=checkpoint["stage_order"],
                stage_name=checkpoint["stage_name"],
                result_fingerprint=checkpoint["result_fingerprint"],
                success=checkpoint["success"],
            )
        except CycleCheckpointLedgerError as exc:
            raise StageCheckpointLedgerCommitterError(
                f"ledger_record_failed:{exc}"
            ) from exc

        receipt = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_stage_checkpoint_commit_receipt",
            "source_stage_checkpoint_fingerprint": checkpoint[
                "stage_result_checkpoint_fingerprint"
            ],
            "previous_cycle_ledger_fingerprint": ledger["cycle_ledger_fingerprint"],
            "updated_cycle_ledger_fingerprint": updated["cycle_ledger_fingerprint"],
            "source_cycle_plan_fingerprint": ledger["source_cycle_fingerprint"],
            "stage_order": checkpoint["stage_order"],
            "stage_name": checkpoint["stage_name"],
            "result_fingerprint": checkpoint["result_fingerprint"],
            "success": checkpoint["success"] is True,
            "completed_stage_count": updated["completed_stage_count"],
            "next_stage_order": updated.get("next_stage_order"),
            "cycle_stopped": updated.get("cycle_stopped") is True,
            "cycle_complete": updated.get("cycle_complete") is True,
            "updated_ledger": updated,
            "commit_only": True,
            "execution_authorized": False,
            "repository_mutation_authorized": False,
            "network_authorized": False,
            "project_command_authorized": False,
            "push_authorized": False,
            "merge_authorized": False,
            "release_authorized": False,
            "promotion_authorized": False,
        }
        receipt["stage_checkpoint_commit_fingerprint"] = _fingerprint(receipt)
        return receipt

    @classmethod
    def verify(cls, receipt):
        value = dict(receipt or {})
        fp = str(value.get("stage_checkpoint_commit_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("stage_checkpoint_commit_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_stage_checkpoint_commit_receipt":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("commit_only") is not True:
            return False

        for key in (
            "source_stage_checkpoint_fingerprint",
            "previous_cycle_ledger_fingerprint",
            "updated_cycle_ledger_fingerprint",
            "source_cycle_plan_fingerprint",
            "result_fingerprint",
        ):
            if len(str(value.get(key) or "")) != 64:
                return False

        updated = dict(value.get("updated_ledger") or {})
        if not CycleCheckpointLedger.verify(updated):
            return False
        if updated.get("cycle_ledger_fingerprint") != value.get(
            "updated_cycle_ledger_fingerprint"
        ):
            return False
        if updated.get("source_cycle_fingerprint") != value.get(
            "source_cycle_plan_fingerprint"
        ):
            return False
        if updated.get("completed_stage_count") != value.get(
            "completed_stage_count"
        ):
            return False
        if updated.get("next_stage_order") != value.get("next_stage_order"):
            return False
        if (updated.get("cycle_stopped") is True) != value.get("cycle_stopped"):
            return False
        if (updated.get("cycle_complete") is True) != value.get("cycle_complete"):
            return False

        checkpoints = list(updated.get("checkpoints") or [])
        if not checkpoints:
            return False
        last = checkpoints[-1]
        if last != {
            "stage_order": value["stage_order"],
            "stage_name": value["stage_name"],
            "result_fingerprint": value["result_fingerprint"],
            "success": value["success"] is True,
        }:
            return False

        return all(
            value.get(field) is False
            for field in cls.AUTHORITY_FIELDS
        )
