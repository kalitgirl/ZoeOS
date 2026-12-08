"""Persistent queue with advisory scheduling and a cooperative exclusive claim."""
from __future__ import annotations

from contextlib import closing
from dataclasses import asdict
import json
from pathlib import Path
import re
import sqlite3
import secrets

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

    def enqueue(self, job_id, output: Path, workload_sha256, configuration: Configuration, *, priority=0):
        self._new_id(job_id)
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
        superseded = {row["retry_of"] for row in rows if row["retry_of"] is not None}
        jobs = []
        candidate = None
        for row in rows:
            job_id = row["job_id"]
            path = _job_path(self.root, job_id)
            output = Path(row["output"])
            item = {"job_id": job_id, "priority": row["priority"], "retry_of": row["retry_of"]}
            if claim is not None and job_id == claim["job_id"]:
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
                if claim is None and candidate is None and result["status"] == "passed":
                    candidate = job_id
            jobs.append(item)
        return {"scope": "advisory_generation_schedule", "jobs": jobs, "candidate_job_id": candidate,
                "resources_reserved": False, "exclusive_slot_occupied": claim is not None,
                "automatic_retry": False, "generation_ready": False}

    def _retry_still_allowed(self, row):
        try:
            status = inspect_job(self.root, row["retry_of"])
        except (OSError, ValueError):
            return False
        return (status["status"] in {"failed", "cancelled", "timed_out"}
                and status.get("output_path") == row["output"]
                and not status["staging_present"] and not status["output_matches_record"])
