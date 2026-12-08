"""Session-scoped local inbox grants. Requests contain no caller-chosen paths."""
from pathlib import Path
import os
import re
import secrets
import stat
from threading import RLock

from .profile_resolver import resolve_profile
from .media_handover import MAX_PENDING
from .job_journal import _sync_dir


class NativeHandover:
    def __init__(self, owner):
        self.owner = owner
        self._lock = RLock()
        self._grants = {}

    def begin(self, profile_id, digest, image_extension, video_extension, *, approved=False):
        if (approved is not True or not isinstance(profile_id, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}', profile_id)
                or not isinstance(digest, str) or not re.fullmatch(r'[a-f0-9]{64}', digest)
                or image_extension not in ('png','jpg','jpeg','webp') or video_extension not in ('mp4','mov','mkv','webm')):
            raise ValueError('Invalid handover request')
        with self._lock:
            if len(self._grants) >= MAX_PENDING:
                raise ValueError('Too many handover grants')
            profile = resolve_profile(self.owner.queue, profile_id, digest)
            token = secrets.token_hex(32)
            folder = self.owner.queue.root / ('.native-media-' + token)
            folder.mkdir(mode=0o700)
            _sync_dir(self.owner.queue.root)
            names = ('reference.'+image_extension, 'driving.'+video_extension)
            self._grants[token] = (profile, digest, names, folder.stat().st_ino)
            return {'scope':'native_media_grant', 'grant':token, 'directory':str(folder),
                    'reference_name':names[0], 'driving_name':names[1], 'generation_ready':False}

    def finish(self, token, prompt, *, approved=False):
        if approved is not True or not isinstance(token, str) or not re.fullmatch(r'[a-f0-9]{64}', token):
            raise ValueError('Invalid handover approval')
        with self._lock:
            grant = self._grants.get(token)
            if grant is None:
                raise ValueError('Unknown or consumed grant')
            profile, digest, names, inode = grant
            folder = self.owner.queue.root / ('.native-media-' + token)
            info = folder.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_ino != inode or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise ValueError('Handover directory changed')
            if set(p.name for p in folder.iterdir()) != set(names):
                raise ValueError('Unexpected or missing inbox files')
            profile = resolve_profile(self.owner.queue, profile.profile_id, digest)
            job_id = 'native-' + token[:32]
            output = self.owner.queue.root / (job_id+'.mp4')
            summary, _ = self.owner.media.prepare(profile, job_id=job_id, output=output,
                 reference_image=folder/names[0], driving_video=folder/names[1], prompt=prompt, approved=True)
            del self._grants[token]
            # Keep original inbox for explicit recovery/retention review.
            return summary
