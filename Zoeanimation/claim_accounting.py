"""Durable cooperative accounting, not an OS memory or device reservation."""
from dataclasses import asdict
import json
from pathlib import Path

from .job_journal import inspect_job
from .resource_budget import Budget, Configuration


def budget_record(budget):
    if not isinstance(budget, Budget):
        raise ValueError("Exact budget required")
    return json.dumps(asdict(budget), sort_keys=True, separators=(",", ":"), allow_nan=False)


def inspect_claim_record(root, row):
    report = {"scope": "cooperative_queue_claim", "status": "idle", "job_id": None,
              "budget": None, "journal_status": None, "physical_resources_reserved": False,
              "automatic_release": False, "generation_ready": False}
    if row is None:
        return report
    report.update(status="needs_review", job_id=row["job_id"], claim_state=row["state"])
    try:
        data = json.loads(row["budget_json"])
        config = Configuration(**data.pop("configuration"))
        budget = Budget(configuration=config, **data)
        if config == Configuration(**json.loads(row["configuration"])):
            report["budget"] = {"ram_bytes": budget.ram_bytes, "vram_bytes": budget.vram_bytes,
                                "storage_bytes": budget.missing_weights_bytes + budget.working_bytes,
                                "backend": config.backend, "precision": config.precision,
                                "evidence": budget.evidence}
    except (TypeError, ValueError, KeyError):
        pass
    try:
        journal = inspect_job(root, row["job_id"])
    except FileNotFoundError:
        journal = {"status": "missing"}
    except (OSError, ValueError):
        journal = {"status": "needs_review"}
    state = journal["status"]
    report["journal_status"] = state
    output = Path(row["output"])
    if row["state"] == "claimed" and state == "missing" and not output.exists() and not output.is_symlink():
        report["status"] = "unstarted_claim" if report["budget"] is not None else "legacy_claim_needs_review"
    elif row["state"] == "dispatching":
        if state == "active":
            report["status"] = "active_dispatch"
        elif (state in {"completed", "failed", "cancelled", "timed_out"}
              and journal.get("output_path") == row["output"] and not journal.get("staging_present")):
            report["status"] = "terminal_awaiting_shutdown_confirmation"
        else:
            report["status"] = "interrupted_or_uncertain_dispatch"
    return report
