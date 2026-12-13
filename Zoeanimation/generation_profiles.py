"""Host-approved fixed profiles and explicit, non-executing recovery review."""
from contextlib import closing
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re

from .adapters.wan_animate_2.request import MODEL_IDS, WanAnimate2Request
from .checkpoint_selection import CheckpointSelection
from .external_components import resolve_component_dependencies
from .job_journal import _job_path
from .resource_budget import Budget, Configuration, Inventory, inspect_resources
from .reviewed_component_loader import ComponentReview
from .reviewed_job import encode_reviewed_job
from .runtime_selection import RuntimeSelection
from .reviewed_submission import ReviewedSubmission, inspect_submission
from .profile_catalogue import store_summary
from .profile_resolver import store_recipe


@dataclass(frozen=True)
class GenerationProfile:
    profile_id: str
    preset: str
    fps: int
    steps: int
    checkpoint: CheckpointSelection
    external: tuple[tuple[str, CheckpointSelection], ...]
    review: ComponentReview
    runtime: RuntimeSelection
    budget: Budget


def profile_digest(profile):
    if not isinstance(profile, GenerationProfile) or not isinstance(profile.profile_id, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}', profile.profile_id):
        raise ValueError('Invalid profile identity')
    if (profile.preset not in MODEL_IDS or type(profile.fps) is not int or not 1 <= profile.fps <= 60
            or type(profile.steps) is not int or not 1 <= profile.steps <= 100
            or not isinstance(profile.checkpoint, CheckpointSelection) or profile.checkpoint.model_id != MODEL_IDS[profile.preset]
            or not isinstance(profile.runtime, RuntimeSelection) or not isinstance(profile.budget, Budget)
            or not isinstance(profile.external, tuple) or any(not isinstance(item, tuple) or len(item) != 2 for item in profile.external)):
        raise ValueError('Invalid fixed profile')
    external = dict(profile.external)
    if len(external) != len(profile.external):
        raise ValueError('Duplicate component role')
    reviewed = encode_reviewed_job(profile.checkpoint, external, profile.review)
    config = profile.budget.configuration
    if (reviewed is None or not isinstance(config, Configuration)
            or config != Configuration('wan_animate_2', profile.checkpoint.revision, profile.runtime.backend, profile.runtime.precision,
                                       config.width, config.height, config.frames, 'none')
            or any(type(n) is not int or not 1 <= n <= 2048 for n in (config.width, config.height))
            or type(config.frames) is not int or not 5 <= config.frames <= 241 or (config.frames-1) % 4
            or profile.budget.missing_weights_bytes != 0):
        raise ValueError('Invalid profile configuration')
    # Validate budget shape, not actual host capacity.
    check = inspect_resources(config, profile.budget, Inventory(config.backend, frozenset({config.precision}), None, None, None))
    if check['blocked']:
        raise ValueError('Invalid profile budget')
    lock = resolve_component_dependencies(profile.checkpoint, external)
    if lock['status'] != 'declared_dependencies_resolved' or lock['lock_sha256'] != profile.review.lock_sha256:
        raise ValueError('Profile component review mismatch')
    payload = dict(profile_id=profile.profile_id, preset=profile.preset, fps=profile.fps, steps=profile.steps,
                   checkpoint=asdict(profile.checkpoint), reviewed=reviewed, runtime=asdict(profile.runtime), budget=asdict(profile.budget))
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def approve_profile(owner, profile, *, expected_sha256, approved=False):
    if approved is not True or profile_digest(profile) != expected_sha256:
        raise ValueError('Explicit exact profile approval required')
    with closing(owner.queue._connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS approved_generation_profile (profile_id TEXT PRIMARY KEY, digest TEXT NOT NULL)')
        existing = db.execute('SELECT digest FROM approved_generation_profile WHERE profile_id=?', (profile.profile_id,)).fetchone()
        if existing is None:
            db.execute('INSERT INTO approved_generation_profile VALUES (?,?)', (profile.profile_id, expected_sha256))
        elif existing['digest'] != expected_sha256:
            raise ValueError('Existing profile ID has a different approval')
        store_summary(db, profile, expected_sha256)
        store_recipe(db, profile, expected_sha256)
    return {'profile_id': profile.profile_id, 'approval_sha256': expected_sha256, 'generation_ready': False}


def prepare_profile_submission(owner, profile, *, job_id, output, reference_image, driving_video, prompt):
    digest = profile_digest(profile)
    with closing(owner.queue._connect()) as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='approved_generation_profile'").fetchone()
        row = db.execute('SELECT digest FROM approved_generation_profile WHERE profile_id=?', (profile.profile_id,)).fetchone() if exists else None
    if row is None or row['digest'] != digest:
        raise ValueError('No matching profile approval')
    c = profile.budget.configuration
    request = WanAnimate2Request(reference_image, driving_video, prompt, profile.preset, c.width, c.height, profile.fps, c.frames, profile.steps)
    submission = ReviewedSubmission(job_id, output, request, profile.checkpoint, profile.external, profile.review, profile.runtime, profile.budget)
    return submission, inspect_submission(owner, submission)


def recover_submission(owner, submission, *, approval_sha256):
    """Rebind supplied private inputs to the durable approval, never resume a worker."""
    report = inspect_submission(owner, submission)
    if report['approval_sha256'] != approval_sha256:
        raise ValueError('Submission changed since approval')
    job = _job_path(owner.queue.root, submission.job_id)
    with closing(owner.queue._connect()) as db:
        db.execute('BEGIN')
        row = db.execute('''SELECT j.*, a.approval_sha256 FROM jobs j JOIN reviewed_submission a ON a.job_id=j.job_id WHERE j.job_id=?''', (submission.job_id,)).fetchone()
        if (row is None or row['approval_sha256'] != approval_sha256 or row['workload'] != report['workload_sha256']
                or Configuration(**json.loads(row['configuration'])) != report['configuration']
                or row['output'] != str(submission.output.parent.resolve() / submission.output.name)):
            raise ValueError('No matching durable submission')
        held = (db.execute('SELECT 1 FROM generation_claim WHERE job_id=?', (submission.job_id,)).fetchone()
                or db.execute('SELECT 1 FROM gpu_batch_reservation WHERE job_id=?', (submission.job_id,)).fetchone())
        superseded = db.execute('SELECT 1 FROM jobs WHERE retry_of=?', (submission.job_id,)).fetchone()
        status = 'needs_recovery_review' if held or superseded or job.exists() or job.is_symlink() else 'approval_matched'
    return {'job_id': submission.job_id, 'status': status, 'automatic_resume': False, 'generation_ready': False}
