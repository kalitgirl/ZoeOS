"""Atomic GPU batch planning, without launching workers or reserving physical memory."""
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import secrets

from .claim_accounting import budget_record
from .gpu_identity import identity_from_diagnostic, identity_record
from .job_journal import _job_path
from .resource_budget import Budget, Configuration, inspect_resources


@dataclass(frozen=True)
class GPUCandidate:
    job_id: str
    budget: Budget
    diagnostic: dict


def reserve_batch(queue, candidates, *, approved=False):
    """Reserve an entire batch or none; existing batches and legacy claims exclude it."""
    if approved is not True:
        raise ValueError("Explicit batch approval required")
    candidates = tuple(candidates)
    if not 1 <= len(candidates) <= 16:
        raise ValueError("Expected one to sixteen GPU candidates")
    with closing(queue._connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if (db.execute("SELECT 1 FROM generation_claim").fetchone()
                or db.execute("SELECT 1 FROM gpu_batch_reservation").fetchone()):
            raise ValueError("Existing generation reservation")
        ids, devices, indices, outputs = set(), set(), set(), set()
        ram_required, ram_available = 0, []
        volumes = {}
        rows = []
        for candidate in candidates:
            if not isinstance(candidate, GPUCandidate) or not isinstance(candidate.budget, Budget):
                raise ValueError("Invalid candidate")
            job_id, budget, diagnostic = candidate.job_id, candidate.budget, candidate.diagnostic
            _job_path(queue.root, job_id)
            row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if row is None or job_id in ids or db.execute("SELECT 1 FROM jobs WHERE retry_of=?", (job_id,)).fetchone():
                raise ValueError("Missing, duplicate or superseded job")
            queue._new_id(job_id)
            output = Path(row['output'])
            if output.exists() or output.is_symlink() or str(output) in outputs:
                raise ValueError("Output conflict")
            if row['retry_of'] is not None and not queue._retry_still_allowed(row):
                raise ValueError("Retry requires review")
            config = Configuration(**json.loads(row['configuration']))
            if config != budget.configuration or config.backend not in ('cuda', 'rocm') or budget.missing_weights_bytes != 0:
                raise ValueError("Exact local GPU budget required")
            selection = diagnostic.get('selection')
            host = diagnostic.get('host')
            inventory = getattr(host, 'inventory', None)
            if inventory is None or getattr(selection, 'precision', None) != config.precision:
                raise ValueError("Matching diagnostic required")
            identity = identity_from_diagnostic(diagnostic, selection, inventory)
            if identity.backend != config.backend or identity.device_uuid in devices or identity.device_index in indices:
                raise ValueError("GPU conflict")
            if inspect_resources(config, budget, inventory)['status'] != 'passed':
                raise ValueError("Individual resource check failed")
            volume = output.parent.stat().st_dev
            if Path(host.storage_root).stat().st_dev != volume:
                raise ValueError("Storage volume mismatch")
            ram_required += budget.ram_bytes
            ram_available.append(inventory.free_ram_bytes)
            group = volumes.setdefault(volume, [0, []])
            group[0] += budget.working_bytes
            group[1].append(inventory.free_storage_bytes)
            ids.add(job_id); devices.add(identity.device_uuid); indices.add(identity.device_index); outputs.add(str(output))
            rows.append((job_id, identity.device_uuid, identity_record(identity), budget_record(budget), str(volume)))
        if ram_required > min(ram_available):
            raise ValueError("Aggregate RAM insufficient")
        if any(required > min(available) for required, available in volumes.values()):
            raise ValueError("Aggregate storage insufficient")
        token = secrets.token_hex(32)
        db.executemany("INSERT INTO gpu_batch_reservation(job_id,gpu_uuid,identity_json,budget_json,volume,token) VALUES(?,?,?,?,?,?)",
                       [(*row, token) for row in rows])
        return token


def inspect_batch(queue):
    with closing(queue._connect()) as db:
        rows = db.execute("SELECT job_id,identity_json,budget_json,volume FROM gpu_batch_reservation ORDER BY job_id").fetchall()
    return {'scope': 'cooperative_gpu_batch_planning', 'reservations': [
        {'job_id': row['job_id'], 'identity': json.loads(row['identity_json']),
         'budget': json.loads(row['budget_json']), 'storage_volume': row['volume']} for row in rows],
        'physical_resources_reserved': False, 'dispatch_enabled': False, 'generation_ready': False}


def release_batch(queue, token, *, approved=False):
    if approved is not True:
        raise ValueError("Explicit release approval required")
    with closing(queue._connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("""SELECT 1 FROM gpu_batch_execution e JOIN gpu_batch_reservation r
                ON e.job_id=r.job_id WHERE r.token=?""", (token,)).fetchone():
            raise ValueError("Dispatched batch requires terminal reconciliation")
        return db.execute("DELETE FROM gpu_batch_reservation WHERE token=?", (token,)).rowcount
