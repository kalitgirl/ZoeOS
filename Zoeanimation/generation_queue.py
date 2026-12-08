"""Persistent queue with advisory scheduling and a cooperative exclusive claim."""
from __future__ import annotations

from contextlib import closing, nullcontext
from dataclasses import asdict
import json
from pathlib import Path
import re
import sqlite3
import secrets
from .claim_accounting import budget_record, inspect_claim_record
from .gpu_identity import identity_from_diagnostic, identity_record

from .job_journal import _job_path, inspect_job
from .resource_budget import Configuration, inspect_resources


class GenerationQueue:
    def __init__(self, journal_root: Path):
        _job_path(journal_root, "validation")
        self.root = journal_root
        self.database = journal_root / "generation_queue.sqlite3"
        with closing(self._connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                seq INTEGER PRIMARY KEY, job_id TEXT UNIQUE NOT NULL,
                output TEXT NOT NULL, workload TEXT NOT NULL,
                configuration TEXT NOT NULL, priority INTEGER NOT NULL,
                retry_of TEXT UNIQUE REFERENCES jobs(job_id))""")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS initial_output ON jobs(output) WHERE retry_of IS NULL")
            db.execute("""CREATE TABLE IF NOT EXISTS generation_claim (
                slot INTEGER PRIMARY KEY CHECK(slot=1), job_id TEXT UNIQUE NOT NULL REFERENCES jobs(job_id),
                token TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN (\'claimed\',\'dispatching\')))""")

            db.execute("""CREATE TABLE IF NOT EXISTS generation_reservation (
                slot INTEGER PRIMARY KEY REFERENCES generation_claim(slot) ON DELETE CASCADE,
                budget_json TEXT NOT NULL)""")

            db.execute("""CREATE TABLE IF NOT EXISTS generation_gpu_binding (
                slot INTEGER PRIMARY KEY REFERENCES generation_claim(slot) ON DELETE CASCADE,
                identity_json TEXT NOT NULL)""")

            db.execute("""CREATE TABLE IF NOT EXISTS gpu_batch_reservation (
                job_id TEXT PRIMARY KEY REFERENCES jobs(job_id), gpu_uuid TEXT UNIQUE NOT NULL,
                identity_json TEXT NOT NULL, budget_json TEXT NOT NULL, volume TEXT NOT NULL,
                token TEXT NOT NULL)""")

            db.execute("""CREATE TABLE IF NOT EXISTS gpu_batch_execution (
                job_id TEXT PRIMARY KEY REFERENCES gpu_batch_reservation(job_id) ON DELETE CASCADE,
                state TEXT NOT NULL CHECK(state IN ('dispatching','terminal','uncertain')),
                outcome TEXT)""")

            db.execute("""CREATE TABLE IF NOT EXISTS reviewed_submission (
                job_id TEXT PRIMARY KEY REFERENCES jobs(job_id), approval_sha256 TEXT NOT NULL)""")

    def _connect(self):
        if self.database.is_symlink():
            raise ValueError("Linked queue database")
        db = sqlite3.connect(self.database, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def _new_id(self, job_id):
        if _job_path(self.root, job_id).exists() or _job_path(self.root, job_id).is_symlink():
            raise ValueError("Job already has a journal")

    def enqueue(self, job_id, output: Path, workload_sha256, configuration: Configuration, *, priority=0, approval_sha256=None, media_binding=None):
        self._new_id(job_id)
        if media_binding is not None and approval_sha256 is None:
            raise ValueError("Media binding requires reviewed submission")
        if approval_sha256 is not None and (not isinstance(approval_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", approval_sha256)):
            raise ValueError("Invalid review digest")
        if (not isinstance(output, Path) or not output.is_absolute()
                or output.suffix.lower() not in (".mp4", ".webm") or output.is_symlink()
                or output.exists() or not output.parent.is_dir()):
            raise ValueError("Expected unused absolute local video output")
        if not isinstance(workload_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", workload_sha256):
            raise ValueError("Expected workload SHA-256")
        if (not isinstance(configuration, Configuration)
                or any(not isinstance(v, str) or not v.strip() for v in
                       (configuration.adapter, configuration.model_revision, configuration.backend,
                        configuration.precision, configuration.offload, configuration.quantization))
                or any(type(v) is not int or v <= 0 for v in
                       (configuration.width, configuration.height, configuration.frames))
                or type(priority) is not int or not -100 <= priority <= 100):
            raise ValueError("Invalid configuration or priority")
        with closing(self._connect()) as db, db:
            db.execute("INSERT INTO jobs(job_id,output,workload,configuration,priority) VALUES(?,?,?,?,?)",
                       (job_id, str(output.parent.resolve() / output.name), workload_sha256,
                        json.dumps(asdict(configuration), sort_keys=True), priority))
            if approval_sha256 is not None:
                db.execute("INSERT INTO reviewed_submission VALUES(?,?)", (job_id, approval_sha256))
            if media_binding is not None:
                from .media_retention import store_binding
                store_binding(db, job_id, media_binding)

    def approve_retry(self, prior_id, new_id, *, approved=False):
        if approved is not True:
            raise ValueError("Explicit retry approval required")
        self._new_id(new_id)
        _job_path(self.root, prior_id)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT * FROM jobs WHERE job_id=?", (prior_id,)).fetchone()
            if prior is None:
                raise ValueError("Unknown prior job")
            status = inspect_job(self.root, prior_id)
            output = Path(prior["output"])
            if (status["status"] not in {"failed", "cancelled", "timed_out"}
                    or status.get("output_path") != str(output) or status["staging_present"]
                    or status["output_matches_record"] or output.exists() or output.is_symlink()):
                raise ValueError("Prior job requires recovery review")
            db.execute("INSERT INTO jobs(job_id,output,workload,configuration,priority,retry_of) VALUES(?,?,?,?,?,?)",
                       (new_id, prior["output"], prior["workload"], prior["configuration"], prior["priority"], prior_id))

    def review_schedule(self, budgets, inventory):
        """Rank waiting jobs, checking exact budgets against supplied inventory."""
        with closing(self._connect()) as db:
            return self._review_schedule(db, budgets, inventory)

    def _review_schedule(self, db, budgets, inventory):
        by_config = {}
        for budget in budgets:
            if budget.configuration in by_config:
                raise ValueError("Duplicate budget configuration")
            by_config[budget.configuration] = budget
        rows = db.execute("SELECT * FROM jobs ORDER BY priority DESC, seq ASC").fetchall()
        claim = db.execute("SELECT job_id, state FROM generation_claim WHERE slot=1").fetchone()
        batch_ids = {r["job_id"] for r in db.execute("SELECT job_id FROM gpu_batch_reservation")}
        superseded = {row["retry_of"] for row in rows if row["retry_of"] is not None}
        jobs = []
        candidate = None
        for row in rows:
            job_id = row["job_id"]
            path = _job_path(self.root, job_id)
            output = Path(row["output"])
            item = {"job_id": job_id, "priority": row["priority"], "retry_of": row["retry_of"]}
            if job_id in batch_ids:
                item["status"] = "gpu_batch_reserved"
            elif claim is not None and job_id == claim["job_id"]:
                item["status"] = claim["state"]
            elif job_id in superseded:
                item["status"] = "superseded"
            elif path.exists() or path.is_symlink():
                item["status"] = "journal_exists"
            elif output.exists() or output.is_symlink():
                item["status"] = "output_exists"
            elif row["retry_of"] is not None and not self._retry_still_allowed(row):
                item["status"] = "retry_requires_review"
            else:
                config = Configuration(**json.loads(row["configuration"]))
                result = inspect_resources(config, by_config.get(config), inventory)
                item.update(status=result["status"], resource_report=result)
                if claim is None and not batch_ids and candidate is None and result["status"] == "passed":
                    candidate = job_id
            jobs.append(item)
        return {"scope": "advisory_generation_schedule", "jobs": jobs, "candidate_job_id": candidate,
                "resources_reserved": False, "exclusive_slot_occupied": claim is not None, "gpu_batch_reserved": bool(batch_ids),
                "automatic_retry": False, "generation_ready": False}

    def _retry_still_allowed(self, row):
        try:
            status = inspect_job(self.root, row["retry_of"])
        except (OSError, ValueError):
            return False
        return (status["status"] in {"failed", "cancelled", "timed_out"}
                and status.get("output_path") == row["output"]
                and not status["staging_present"] and not status["output_matches_record"])


    def claim_next(self, job_id, budgets, inventory, *, approved=False, device_report=None):
        """Atomically claim the reviewed top eligible job; one slot per queue."""
        if approved is not True:
            raise ValueError("Explicit claim approval required")
        _job_path(self.root, job_id)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            budgets = tuple(budgets)
            review = self._review_schedule(db, budgets, inventory)
            if review["candidate_job_id"] != job_id:
                return None
            row = db.execute("SELECT configuration FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            config = Configuration(**json.loads(row["configuration"]))
            reserved = next(b for b in budgets if b.configuration == config)
            identity = None
            if config.backend in ("cuda", "rocm"):
                from .runtime_selection import RuntimeSelection
                selection = device_report.get("selection") if isinstance(device_report, dict) else None
                if (not isinstance(selection, RuntimeSelection) or selection.backend != config.backend
                        or selection.precision != config.precision):
                    raise ValueError("Matching GPU diagnostic required")
                identity = identity_from_diagnostic(device_report, selection, inventory)
                output = Path(db.execute("SELECT output FROM jobs WHERE job_id=?", (job_id,)).fetchone()["output"])
                if Path(device_report["host"].storage_root).stat().st_dev != output.parent.stat().st_dev:
                    raise ValueError("Inventory storage volume mismatch")
            token = secrets.token_hex(32)
            db.execute("INSERT INTO generation_claim VALUES(1,?,?,?)", (job_id, token, "claimed"))
            db.execute("INSERT INTO generation_reservation VALUES(1,?)", (budget_record(reserved),))
            if identity is not None:
                db.execute("INSERT INTO generation_gpu_binding VALUES(1,?)", (identity_record(identity),))
            return token

    def release_unstarted(self, job_id, token):
        """Only an undispatched claim can be released without recovery review."""
        with closing(self._connect()) as db, db:
            row = db.execute("DELETE FROM generation_claim WHERE slot=1 AND job_id=? AND token=? AND state='claimed'",
                             (job_id, token))
            return row.rowcount == 1

    def dispatch_claim(self, job_id, token, request, *, checkpoint, external_components,
                       component_review, budget, inventory, confirm_model_load=False,
                       timeout=3600, cancel=None, runtime_selection=None, host_report=None, device_report=None,
                       control_session=None):
        """Explicit dispatch; an ambiguous interruption retains the slot."""
        from .adapters.wan_animate_2.request import prepare_request
        from .checkpoint_selection import CheckpointSelection
        from .reviewed_job import encode_reviewed_job
        from .worker_evidence import workload_fingerprint
        from .job_journal import run_recoverable
        from .runtime_selection import RuntimeSelection
        from .host_inventory import HostInventoryReport
        from .job_control import JobControlSession
        from threading import Event

        if control_session is not None:
            if not isinstance(control_session, JobControlSession) or (cancel is not None and not isinstance(cancel, Event)):
                raise ValueError("Invalid owner control session or cancellation event")
            control_session.validate_queue(self)

        if confirm_model_load is not True:
            raise ValueError("Explicit model loading consent required")
        plan = prepare_request(request)
        if not isinstance(checkpoint, CheckpointSelection) or checkpoint.model_id != plan.model_id:
            raise ValueError("Exact checkpoint required")
        if encode_reviewed_job(checkpoint, external_components, component_review) is None:
            raise ValueError("Explicit component review required")
        runtime = RuntimeSelection("cpu", "fp32") if runtime_selection is None else runtime_selection
        if not isinstance(runtime, RuntimeSelection):
            raise ValueError("Explicit runtime selection required")
        identity = None
        if runtime.backend in ("cuda", "rocm"):
            identity = identity_from_diagnostic(device_report, runtime, inventory)
            host_report = device_report["host"]
        elif runtime.backend == "mps":
            if (not isinstance(host_report, HostInventoryReport) or host_report.inventory != inventory
                    or host_report.device_index is not None):
                raise ValueError("Accelerator dispatch requires matching inventory for Metal")
        config = Configuration(plan.adapter_id, checkpoint.revision, runtime.backend, runtime.precision,
                               plan.width, plan.height, plan.segment_frame_length, "none")
        workload = workload_fingerprint(plan)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""SELECT jobs.*, generation_claim.state FROM jobs
                JOIN generation_claim ON jobs.job_id=generation_claim.job_id
                WHERE generation_claim.slot=1 AND jobs.job_id=? AND generation_claim.token=?""",
                (job_id, token)).fetchone()
            if row is None or row["state"] != "claimed":
                raise ValueError("Claim unavailable or already dispatched")
            if Configuration(**json.loads(row["configuration"])) != config or row["workload"] != workload:
                raise ValueError("Request does not match queued configuration/workload")
            if inspect_resources(config, budget, inventory)["status"] != "passed":
                raise ValueError("Current resource check did not pass")
            reserved = db.execute("SELECT budget_json FROM generation_reservation WHERE slot=1").fetchone()
            if reserved is None or reserved["budget_json"] != budget_record(budget):
                raise ValueError("Claim budget changed; release and review again")
            binding = db.execute("SELECT identity_json FROM generation_gpu_binding WHERE slot=1").fetchone()
            if identity is not None and (binding is None or binding["identity_json"] != identity_record(identity)):
                raise ValueError("GPU identity changed; release and review again")
            if identity is None and binding is not None:
                raise ValueError("Unexpected GPU binding")
            self._new_id(job_id)
            output = Path(row["output"])
            if runtime.backend != "cpu" and Path(host_report.storage_root).stat().st_dev != output.parent.stat().st_dev:
                raise ValueError("Inventory storage volume mismatch")
            if output.exists() or output.is_symlink() or (row["retry_of"] is not None and not self._retry_still_allowed(row)):
                raise ValueError("Output or retry state changed")
            db.execute("UPDATE generation_claim SET state='dispatching' WHERE slot=1")
        # No finally-release: exceptions and parent death require explicit recovery.
        registration = control_session.running(self, job_id, cancel) if control_session is not None else nullcontext(cancel)
        with registration as owned_cancel:
            report = run_recoverable(request, output, journal_root=self.root, job_id=job_id,
                                     checkpoint=checkpoint, external_components=external_components,
                                     component_review=component_review, device=runtime.torch_device,
                                     runtime_selection=runtime, gpu_identity=identity,
                                     confirm_model_load=True, timeout=timeout, cancel=owned_cancel)
        self.release_finished(job_id, token, processes_stopped=True)
        return report

    def release_finished(self, job_id, token, *, processes_stopped=False):
        """Require caller-confirmed shutdown and a matching terminal journal."""
        if processes_stopped is not True:
            raise ValueError("Explicit confirmation of process shutdown required")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""SELECT jobs.output FROM jobs JOIN generation_claim
                ON jobs.job_id=generation_claim.job_id WHERE generation_claim.slot=1
                AND jobs.job_id=? AND generation_claim.token=? AND generation_claim.state='dispatching'""",
                (job_id, token)).fetchone()
            if row is None:
                return False
            status = inspect_job(self.root, job_id)
            if (status["status"] not in {"completed", "failed", "cancelled", "timed_out"}
                    or status["staging_present"] or status.get("output_path") != row["output"]):
                raise ValueError("Terminal job recovery review required")
            db.execute("DELETE FROM generation_claim WHERE slot=1")
            return True

    def inspect_claim(self):
        """Inspect durable accounting and journal state; no token disclosure or mutation."""
        with closing(self._connect()) as db, db:
            db.execute("BEGIN")
            row = db.execute("""SELECT c.job_id,c.state,j.output,j.configuration,r.budget_json,g.identity_json
                FROM generation_claim c JOIN jobs j ON j.job_id=c.job_id
                LEFT JOIN generation_reservation r ON r.slot=c.slot
                LEFT JOIN generation_gpu_binding g ON g.slot=c.slot WHERE c.slot=1""").fetchone()
            report = inspect_claim_record(self.root, dict(row) if row is not None else None)
            report["gpu_binding"] = json.loads(row["identity_json"]) if row is not None and row["identity_json"] else None
            return report

    def reconcile_claim(self, job_id, token, *, approved=False, processes_stopped=False):
        """Release only a verified terminal dispatch after explicit operator review.

        Missing, interrupted or ambiguous journals remain held. This does not
        infer process death from a released file lease or elapsed time.
        """
        if approved is not True or processes_stopped is not True:
            raise ValueError("Explicit recovery and shutdown confirmation required")
        return self.release_finished(job_id, token, processes_stopped=True)
