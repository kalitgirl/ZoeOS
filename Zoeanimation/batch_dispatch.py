"""Explicit concurrent batch dispatch; durable reservations survive uncertainty."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
from dataclasses import dataclass
import json
from pathlib import Path
from threading import Event

from .adapters.wan_animate_2.request import prepare_request
from .checkpoint_selection import CheckpointSelection
from .claim_accounting import budget_record
from .gpu_identity import identity_from_diagnostic, identity_record
from .job_journal import inspect_job
from .resource_budget import Configuration, inspect_resources
from .reviewed_job import encode_reviewed_job
from .worker_evidence import workload_fingerprint


@dataclass(frozen=True)
class BatchJob:
    candidate: object
    request: object
    checkpoint: CheckpointSelection
    external_components: dict
    component_review: object
    cancel: Event
    timeout: float = 3600


def dispatch_batch(queue, token, jobs, *, confirm_model_load=False, control_session=None):
    """Validate the entire reserved batch before starting independent workers."""
    if confirm_model_load is not True:
        raise ValueError('Explicit batch model loading consent required')
    from .job_journal import run_recoverable
    from .job_control import JobControlSession
    if control_session is not None:
        if not isinstance(control_session, JobControlSession):
            raise ValueError("Invalid owner control session")
        control_session.validate_queue(queue)
    jobs = tuple(jobs)
    if not 1 <= len(jobs) <= 16 or any(not isinstance(j, BatchJob) for j in jobs):
        raise ValueError('Invalid batch jobs')
    if len({id(j.cancel) for j in jobs}) != len(jobs) or any(not isinstance(j.cancel, Event) for j in jobs):
        raise ValueError('Independent cancellation events required')
    prepared = []
    with closing(queue._connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        rows = {r['job_id']: r for r in db.execute('''SELECT r.*, j.output,j.configuration,j.workload,j.retry_of
            FROM gpu_batch_reservation r JOIN jobs j ON r.job_id=j.job_id WHERE r.token=?''', (token,))}
        if not rows or len(rows) != len(jobs) or set(rows) != {j.candidate.job_id for j in jobs}:
            raise ValueError('Exact reserved batch required')
        if db.execute('SELECT 1 FROM gpu_batch_execution').fetchone():
            raise ValueError('Batch already dispatched')
        ram, available, volumes = 0, [], {}
        for job in jobs:
            c = job.candidate
            row = rows[c.job_id]
            runtime = c.diagnostic['selection']
            host = c.diagnostic['host']
            identity = identity_from_diagnostic(c.diagnostic, runtime, host.inventory)
            plan = prepare_request(job.request)
            if not isinstance(job.checkpoint, CheckpointSelection) or job.checkpoint.model_id != plan.model_id:
                raise ValueError('Exact checkpoint required')
            if encode_reviewed_job(job.checkpoint, job.external_components, job.component_review) is None:
                raise ValueError('Component review required')
            config = Configuration(plan.adapter_id, job.checkpoint.revision, runtime.backend, runtime.precision,
                                   plan.width, plan.height, plan.segment_frame_length, 'none')
            if (config != Configuration(**json.loads(row['configuration'])) or workload_fingerprint(plan) != row['workload']
                    or budget_record(c.budget) != row['budget_json'] or identity_record(identity) != row['identity_json']):
                raise ValueError('Reserved workload, budget or GPU changed')
            if inspect_resources(config, c.budget, host.inventory)['status'] != 'passed':
                raise ValueError('Current resource check failed')
            queue._new_id(c.job_id)
            output = Path(row['output'])
            volume = str(output.parent.stat().st_dev)
            if volume != row['volume'] or str(Path(host.storage_root).stat().st_dev) != volume:
                raise ValueError('Storage volume changed')
            if output.exists() or output.is_symlink() or (row['retry_of'] is not None and not queue._retry_still_allowed(row)):
                raise ValueError('Output or retry state changed')
            if db.execute('SELECT 1 FROM jobs WHERE retry_of=?', (c.job_id,)).fetchone():
                raise ValueError('Job superseded')
            ram += c.budget.ram_bytes
            available.append(host.inventory.free_ram_bytes)
            group = volumes.setdefault(volume, [0, []])
            group[0] += c.budget.working_bytes
            group[1].append(host.inventory.free_storage_bytes)
            prepared.append((job, output, runtime, identity))
        if ram > min(available) or any(need > min(free) for need, free in volumes.values()):
            raise ValueError('Aggregate resource check failed')
        db.executemany("INSERT INTO gpu_batch_execution VALUES (?,'dispatching',NULL)", [(key,) for key in rows])

    def execute(entry):
        job, output, runtime, identity = entry
        job_id = job.candidate.job_id
        state, outcome = 'uncertain', 'execution_error'
        try:
            registration = control_session.running(queue, job_id, job.cancel) if control_session is not None else nullcontext(job.cancel)
            with registration as owned_cancel:
                result = run_recoverable(job.request, output, journal_root=queue.root, job_id=job_id,
                    checkpoint=job.checkpoint, external_components=job.external_components,
                    component_review=job.component_review, device=runtime.torch_device,
                    runtime_selection=runtime, gpu_identity=identity, confirm_model_load=True,
                    timeout=job.timeout, cancel=owned_cancel)
            journal = inspect_job(queue.root, job_id)
            if (journal['status'] in {'completed','failed','cancelled','timed_out'}
                    and journal['status'] == result['status'] and journal.get('output_path') == str(output)
                    and not journal['staging_present']):
                state, outcome = 'terminal', journal['status']
        except Exception:
            pass  # No automatic retry; retain reservations and allow sibling jobs to finish.
        with closing(queue._connect()) as db, db:
            db.execute('UPDATE gpu_batch_execution SET state=?,outcome=? WHERE job_id=?', (state, outcome, job_id))
        return {'job_id':job_id, 'state':state, 'outcome':outcome}

    with ThreadPoolExecutor(max_workers=len(prepared)) as pool:
        results = list(pool.map(execute, prepared))
    return {'jobs':results, 'generation_ready':False, 'reservations_retained':True}


def inspect_execution(queue):
    """Durable phase-level status; not frame-level inference progress."""
    with closing(queue._connect()) as db:
        return [dict(r) for r in db.execute('''SELECT r.job_id, COALESCE(e.state,'reserved') AS state,e.outcome
            FROM gpu_batch_reservation r LEFT JOIN gpu_batch_execution e ON r.job_id=e.job_id ORDER BY r.job_id''')]


def release_finished_batch(queue, token, *, approved=False, processes_stopped=False):
    if approved is not True or processes_stopped is not True:
        raise ValueError('Explicit terminal recovery and shutdown confirmation required')
    with closing(queue._connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        rows = db.execute('''SELECT r.job_id,j.output,e.state,e.outcome FROM gpu_batch_reservation r
            JOIN jobs j ON r.job_id=j.job_id LEFT JOIN gpu_batch_execution e ON r.job_id=e.job_id WHERE r.token=?''', (token,)).fetchall()
        for row in rows:
            if row['state'] != 'terminal':
                raise ValueError('Uncertain or active batch member')
            journal = inspect_job(queue.root, row['job_id'])
            if (journal['status'] != row['outcome'] or journal['staging_present']
                    or journal.get('output_path') != row['output']):
                raise ValueError('Terminal journal changed')
        return db.execute('DELETE FROM gpu_batch_reservation WHERE token=?', (token,)).rowcount
