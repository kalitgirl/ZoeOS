"""Trusted-host reviewed submission; no HTTP launch, downloads or automatic retries."""
from contextlib import closing
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path

from .adapters.wan_animate_2.request import WanAnimate2Request, prepare_request
from .checkpoint_selection import CheckpointSelection
from .external_components import resolve_component_dependencies
from .job_journal import _job_path
from .resource_budget import Budget, Configuration, inspect_resources
from .reviewed_component_loader import ComponentReview
from .reviewed_job import encode_reviewed_job
from .runtime_selection import RuntimeSelection
from .worker_evidence import workload_fingerprint


@dataclass(frozen=True)
class ReviewedSubmission:
    job_id: str
    output: Path
    request: WanAnimate2Request
    checkpoint: CheckpointSelection
    external: tuple[tuple[str, CheckpointSelection], ...]
    review: ComponentReview
    runtime: RuntimeSelection
    budget: Budget


def inspect_submission(owner, submission: ReviewedSubmission):
    """Recompute exact inputs and reviewed snapshot identity without model loading."""
    if not isinstance(submission, ReviewedSubmission):
        raise ValueError('Reviewed submission required')
    _job_path(owner.queue.root, submission.job_id)
    output = submission.output
    if (not isinstance(output, Path) or not output.is_absolute() or output.is_symlink()
            or output.exists() or not output.parent.is_dir() or output.suffix.lower() not in ('.mp4', '.webm')):
        raise ValueError('Expected unused absolute video output')
    if not isinstance(submission.external, tuple) or any(not isinstance(item, tuple) or len(item) != 2 for item in submission.external):
        raise ValueError('Expected immutable component selections')
    external = dict(submission.external)
    if len(external) != len(submission.external):
        raise ValueError('Duplicate external role')
    plan = prepare_request(submission.request)
    if not isinstance(submission.checkpoint, CheckpointSelection) or submission.checkpoint.model_id != plan.model_id:
        raise ValueError('Checkpoint model mismatch')
    reviewed = encode_reviewed_job(submission.checkpoint, external, submission.review)
    if reviewed is None or not isinstance(submission.runtime, RuntimeSelection) or not isinstance(submission.budget, Budget):
        raise ValueError('Exact reviewed runtime and budget required')
    runtime = submission.runtime
    config = Configuration(plan.adapter_id, submission.checkpoint.revision, runtime.backend, runtime.precision,
                           plan.width, plan.height, plan.segment_frame_length, 'none')
    if submission.budget.configuration != config or submission.budget.missing_weights_bytes != 0:
        raise ValueError('Exact local model budget required')
    lock = resolve_component_dependencies(submission.checkpoint, external)
    if lock['status'] != 'declared_dependencies_resolved' or lock['lock_sha256'] != submission.review.lock_sha256:
        raise ValueError('Reviewed component lock mismatch')
    workload = workload_fingerprint(plan)
    payload = {'job_id': submission.job_id, 'output': str(output.parent.resolve() / output.name),
               'workload_sha256': workload, 'checkpoint': asdict(submission.checkpoint),
               'reviewed_job': reviewed, 'runtime': asdict(runtime), 'budget': asdict(submission.budget)}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    return {'scope': 'reviewed_submission', 'job_id': submission.job_id, 'approval_sha256': digest,
            'workload_sha256': workload, 'configuration': config, 'generation_ready': False}


def submit_reviewed(owner, submission, *, approval_sha256, approved=False, priority=0, media_binding=None):
    if approved is not True:
        raise ValueError('Explicit submission approval required')
    report = inspect_submission(owner, submission)
    if report['approval_sha256'] != approval_sha256:
        raise ValueError('Submission changed since approval')
    owner.queue.enqueue(submission.job_id, submission.output, report['workload_sha256'], report['configuration'],
                        priority=priority, approval_sha256=approval_sha256, media_binding=media_binding)
    return {'job_id': submission.job_id, 'status': 'queued', 'generation_ready': False}


def dispatch_reviewed(owner, submission, *, approval_sha256, inventory, confirm_model_load=False,
                      device_report=None, host_report=None, timeout=3600, cancel=None):
    """One explicit attempt; if not selected, do not start any other job."""
    if confirm_model_load is not True:
        raise ValueError('Explicit model loading consent required')
    report = inspect_submission(owner, submission)
    if report['approval_sha256'] != approval_sha256:
        raise ValueError('Submission changed since approval')
    with closing(owner.queue._connect()) as db:
        row = db.execute('SELECT approval_sha256 FROM reviewed_submission WHERE job_id=?', (submission.job_id,)).fetchone()
    if row is None or row['approval_sha256'] != approval_sha256:
        raise ValueError('No matching durable submission approval')
    if inspect_resources(report['configuration'], submission.budget, inventory)['status'] != 'passed':
        raise ValueError('Current resource check failed')
    token = owner.queue.claim_next(submission.job_id, [submission.budget], inventory, approved=True, device_report=device_report)
    if token is None:
        return {'job_id': submission.job_id, 'status': 'not_selected', 'generation_ready': False}
    try:
        return owner.dispatch_claim(submission.job_id, token, submission.request, checkpoint=submission.checkpoint,
                                    external_components=dict(submission.external), component_review=submission.review,
                                    budget=submission.budget, inventory=inventory, runtime_selection=submission.runtime,
                                    host_report=host_report, device_report=device_report, confirm_model_load=True,
                                    timeout=timeout, cancel=cancel)
    except BaseException:
        # Only undispatched claims are releasable; an uncertain dispatch stays held.
        owner.queue.release_unstarted(submission.job_id, token)
        raise
