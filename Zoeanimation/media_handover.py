"""Trusted-host media snapshots and one-use authenticated submission tickets."""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
from threading import RLock

from .generation_profiles import prepare_profile_submission
from .job_journal import _job_path, _sync_dir
from .reviewed_submission import ReviewedSubmission, submit_reviewed

IMAGE_LIMIT = 64 * 1024**2
VIDEO_LIMIT = 512 * 1024**2
MAX_PENDING = 8
MAX_LAUNCH_RECORDS = 32


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _copy_media(source, destination, limit):
    if not isinstance(source, Path) or not source.is_absolute():
        raise ValueError('Expected absolute local media')
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= limit:
            raise ValueError('Invalid media type or size')
        digest = hashlib.sha256()
        total = 0
        out = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(out, 'wb') as target:
            for chunk in iter(lambda: stream.read(1024**2), b''):
                total += len(chunk)
                if total > limit or total > before.st_size:
                    raise ValueError('Media size changed')
                target.write(chunk)
                digest.update(chunk)
            if total != before.st_size or _identity(before) != _identity(os.fstat(stream.fileno())) or _identity(before) != _identity(source.lstat()):
                raise ValueError('Media changed while copying')
            target.flush()
            os.fchmod(target.fileno(), 0o400)
            os.fsync(target.fileno())
        return {'sha256': digest.hexdigest(), 'bytes': total}


def _verify_media(path, expected_hash, expected_size):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size != expected_size or before.st_mode & 0o277:
            raise ValueError('Staged media changed')
        digest = hashlib.sha256()
        total = 0
        for chunk in iter(lambda: stream.read(1024**2), b''):
            total += len(chunk)
            if total > expected_size:
                raise ValueError('Staged media changed')
            digest.update(chunk)
        if (total != expected_size or digest.hexdigest() != expected_hash
                or _identity(before) != _identity(os.fstat(stream.fileno())) or _identity(before) != _identity(path.lstat())):
            raise ValueError('Staged media changed')


@dataclass(frozen=True)
class PreparedMedia:
    submission: ReviewedSubmission
    approval_sha256: str
    reference_sha256: str
    reference_bytes: int
    driving_sha256: str
    driving_bytes: int
    profile_id: str

    def summary(self, ticket):
        return {'ticket': ticket, 'job_id': self.submission.job_id, 'profile_id': self.profile_id,
                'approval_sha256': self.approval_sha256,
                'reference_sha256': self.reference_sha256, 'reference_bytes': self.reference_bytes,
                'driving_sha256': self.driving_sha256, 'driving_bytes': self.driving_bytes,
                'generation_ready': False}


class MediaHandover:
    """No arbitrary path ingestion over HTTP; only the trusted host may prepare."""
    def __init__(self, owner):
        self.owner = owner
        self._lock = RLock()
        self._pending = {}
        self._submitted = {}

    def prepare(self, profile, *, job_id, output, reference_image, driving_video, prompt, approved=False):
        if approved is not True:
            raise ValueError('Explicit media copying approval required')
        _job_path(self.owner.queue.root, job_id)
        if not isinstance(prompt, str) or not 0 < len(prompt.strip().encode('utf-8')) <= 4096:
            raise ValueError('Invalid animation instructions')
        if (not isinstance(reference_image, Path) or reference_image.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.webp')
                or not isinstance(driving_video, Path) or driving_video.suffix.lower() not in ('.mp4', '.mov', '.mkv', '.webm')):
            raise ValueError('Invalid media extension')
        with self._lock:
            if len(self._pending) >= MAX_PENDING or any(x.submission.job_id == job_id for x in self._pending.values()):
                raise ValueError('Pending review limit or duplicate job')
            ticket = secrets.token_hex(32)
            folder = self.owner.queue.root / ('.reviewed-media-' + ticket)
            folder.mkdir(mode=0o700)
            try:
                ref = folder / ('reference' + reference_image.suffix.lower())
                drive = folder / ('driving' + driving_video.suffix.lower())
                a = _copy_media(reference_image, ref, IMAGE_LIMIT)
                b = _copy_media(driving_video, drive, VIDEO_LIMIT)
                _sync_dir(folder)
                _sync_dir(self.owner.queue.root)
                submission, report = prepare_profile_submission(self.owner, profile, job_id=job_id, output=output,
                    reference_image=ref, driving_video=drive, prompt=prompt.strip())
                entry = PreparedMedia(submission, report['approval_sha256'], a['sha256'], a['bytes'], b['sha256'], b['bytes'], profile.profile_id)
                _verify_media(ref, entry.reference_sha256, entry.reference_bytes)
                _verify_media(drive, entry.driving_sha256, entry.driving_bytes)
                self._pending[ticket] = entry
                return entry.summary(ticket), submission
            except BaseException:
                shutil.rmtree(folder)
                raise

    def inspect(self):
        with self._lock:
            return {'scope': 'prepared_media_reviews', 'reviews': [entry.summary(ticket) for ticket, entry in self._pending.items()], 'generation_ready': False}

    def detail(self, ticket):
        with self._lock:
            entry = self._pending.get(ticket) if isinstance(ticket, str) else None
            if entry is None:
                raise ValueError("Unknown prepared review")
            return dict(entry.summary(ticket), prompt=entry.submission.request.prompt)

    def launch_entry(self, job_id):
        with self._lock:
            entry = self._submitted.get(job_id)
            if entry is None:
                raise ValueError("No session launch record; explicit recovery required")
            return entry

    def retire_launch_entry(self, job_id, entry):
        with self._lock:
            if self._submitted.get(job_id) is entry:
                del self._submitted[job_id]

    def submit(self, ticket, approval_sha256, *, approved=False):
        if approved is not True or not isinstance(ticket, str) or not re.fullmatch(r'[a-f0-9]{64}', ticket):
            raise ValueError('Explicit valid ticket approval required')
        with self._lock:
            entry = self._pending.get(ticket)
            if entry is None or approval_sha256 != entry.approval_sha256:
                raise ValueError('Unknown, consumed or changed review')
            _verify_media(entry.submission.request.reference_image, entry.reference_sha256, entry.reference_bytes)
            _verify_media(entry.submission.request.driving_video, entry.driving_sha256, entry.driving_bytes)
            if len(self._submitted) >= MAX_LAUNCH_RECORDS:
                raise ValueError("Session launch record limit reached")
            binding = dict(folder_id=ticket, reference_name=entry.submission.request.reference_image.name,
                           reference_sha256=entry.reference_sha256, reference_bytes=entry.reference_bytes,
                           driving_name=entry.submission.request.driving_video.name,
                           driving_sha256=entry.driving_sha256, driving_bytes=entry.driving_bytes)
            result = submit_reviewed(self.owner, entry.submission, approval_sha256=approval_sha256, approved=True, media_binding=binding)
            self._submitted[entry.submission.job_id] = entry
            del self._pending[ticket]
            return result
