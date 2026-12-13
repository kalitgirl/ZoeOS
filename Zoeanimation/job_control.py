"""Owner-session control boundary; no HTTP endpoint or native credential transfer."""
from contextlib import contextmanager
import secrets
from threading import Event, RLock

from .job_journal import _job_path
from .queue_controls import reprioritise


class JobControlSession:
    """Trusted host creates one session and retains its secret in memory.

    A cancellation is a request, not confirmation of shutdown. Attempts are
    scoped to this session; restart requires a new owner session.
    """
    def __init__(self, queue, *, media_handover=None, native_handover=None, launch_review=None, managed_launch=None):
        self._queue = queue
        self._secret = secrets.token_hex(32)
        self._lock = RLock()
        self._active = {}
        self._media = media_handover
        self._native = native_handover
        self._launch = launch_review
        self._managed = managed_launch

    def owner_credential(self):
        """For the trusted owner only; never include in monitor snapshots."""
        return self._secret

    def validate_queue(self, queue):
        if queue is not self._queue:
            raise ValueError('Control session belongs to another queue')

    @contextmanager
    def running(self, queue, job_id, cancel=None):
        self.validate_queue(queue)
        _job_path(queue.root, job_id)
        if cancel is not None and not isinstance(cancel, Event):
            raise ValueError('Expected a cancellation Event')
        event = cancel if cancel is not None else Event()
        attempt = secrets.token_hex(16)
        with self._lock:
            if job_id in self._active or any(entry[1] is event for entry in self._active.values()):
                raise ValueError('Job or cancellation event already registered')
            self._active[job_id] = (attempt, event)
        try:
            yield event
        finally:
            with self._lock:
                self._active.pop(job_id, None)

    def request(self, credential, command):
        """Strict structured commands; no arbitrary shell, paths or process IDs."""
        if (not isinstance(credential, str) or len(credential) != 64
                or not credential.isascii() or not secrets.compare_digest(credential, self._secret)):
            raise PermissionError('Invalid owner credential')
        if not isinstance(command, dict):
            raise ValueError('Invalid command')
        action = command.get('action')
        # Media verification may read large files; never hold the worker-control lock.
        if action == 'generation_history' and set(command) == {'action', 'before_seq'}:
            from .output_history import history
            return history(self._queue, before_seq=command['before_seq'])
        if action == 'animation_library' and set(command) == {'action', 'query', 'completed_only', 'before_seq'}:
            from .output_history import search_library
            return search_library(self._queue, query=command['query'], completed_only=command['completed_only'],
                                  before_seq=command['before_seq'])
        if action == 'inspect_preview_catalogue' and set(command) == {'action'}:
            from .preview_catalogue import inspect_catalogue
            return inspect_catalogue(self._queue)
        if action == 'remove_catalogue_preview' and set(command) == {'action', 'artifact_sha256', 'format', 'artifact_bytes', 'snapshot_sha256', 'approved'}:
            from .preview_catalogue import remove_catalogue_preview
            return remove_catalogue_preview(self._queue, command['artifact_sha256'], command['format'],
                                            command['artifact_bytes'], command['snapshot_sha256'],
                                            approved=command['approved'])
        if action == 'preview_catalogue' and set(command) == {'action', 'lease_id'}:
            from .preview_catalogue import preview_catalogue
            return preview_catalogue(self._queue, command['lease_id'])
        if action == 'store_preview' and set(command) == {'action', 'lease_id', 'payload'}:
            from .preview_catalogue import preview_catalogue
            if not isinstance(command['payload'], dict):
                raise ValueError('Invalid preview')
            return preview_catalogue(self._queue, command['lease_id'], payload=command['payload'])
        if action == 'playback_cache' and set(command) == {'action'}:
            from .output_management import inspect_cache
            return inspect_cache(self._queue)
        if action == 'acquire_playback' and set(command) == {'action', 'job_id', 'include_preview'}:
            from .playback_snapshot import prepare_playback
            if type(command['include_preview']) is not bool:
                raise ValueError('Invalid preview option')
            return prepare_playback(self._queue, command['job_id'], lease=True,
                                    include_preview=command['include_preview'])
        if action == 'acquire_playback' and set(command) == {'action', 'job_id'}:
            from .playback_snapshot import prepare_playback
            return prepare_playback(self._queue, command['job_id'], lease=True)
        if action == 'inspect_playback_lease' and set(command) == {'action', 'lease_id', 'job_id', 'artifact_sha256', 'format'}:
            from .playback_leases import inspect_playback_lease
            return inspect_playback_lease(self._queue, command['lease_id'], command['job_id'],
                                          command['artifact_sha256'], command['format'])
        if action == 'release_playback' and set(command) == {'action', 'lease_id', 'approved'}:
            from .playback_leases import release_playback
            return release_playback(self._queue, command['lease_id'], approved=command['approved'])
        if action == 'prepare_playback' and set(command) == {'action', 'job_id'}:
            from .playback_snapshot import prepare_playback
            return prepare_playback(self._queue, command['job_id'])
        if action == 'retrieve_video' and set(command) == {'action', 'job_id'}:
            from .output_history import retrieve_video
            return retrieve_video(self._queue, command['job_id'])
        if action == 'launch_preflight' and set(command) == {'action', 'job_id', 'approved'} and self._launch is not None:
            if self._managed is not None:
                return self._managed.preflight(command['job_id'], approved=command['approved'])
            return self._launch.inspect(command['job_id'], approved=command['approved'])
        if action == 'start_generation' and set(command) == {'action', 'job_id', 'approval_sha256', 'approved'} and self._managed is not None:
            return self._managed.start(command['job_id'], command['approval_sha256'], approved=command['approved'])
        if action == 'managed_launch_status' and set(command) == {'action'} and self._managed is not None:
            return self._managed.inspect()
        if action == 'cancel_managed_launch' and set(command) == {'action', 'job_id', 'launch_id', 'approved'} and self._managed is not None:
            return self._managed.cancel(command['job_id'], command['launch_id'], approved=command['approved'])
        if action == 'begin_native_media' and set(command) == {'action', 'profile_id', 'approval_sha256', 'image_extension', 'video_extension', 'approved'} and self._native is not None:
            return self._native.begin(command['profile_id'], command['approval_sha256'], command['image_extension'], command['video_extension'], approved=command['approved'])
        if action == 'finish_native_media' and set(command) == {'action', 'grant', 'prompt', 'approved'} and self._native is not None:
            return self._native.finish(command['grant'], command['prompt'], approved=command['approved'])
        if action == 'prepared_media' and set(command) == {'action'} and self._media is not None:
            return self._media.inspect()
        if action == 'prepared_detail' and set(command) == {'action', 'ticket'} and self._media is not None:
            return self._media.detail(command['ticket'])
        if action == 'submit_prepared' and set(command) == {'action', 'ticket', 'approval_sha256', 'approved'} and self._media is not None:
            return self._media.submit(command['ticket'], command['approval_sha256'], approved=command['approved'])
        with self._lock:
            if action == 'inspect' and set(command) == {'action'}:
                return {'jobs': [{'job_id': job_id, 'attempt_id': attempt,
                                  'cancellation_requested': event.is_set()}
                                 for job_id, (attempt, event) in sorted(self._active.items())],
                        'generation_ready': False}
            if action == 'profiles' and set(command) == {'action'}:
                from .profile_catalogue import inspect_catalogue
                return inspect_catalogue(self._queue)
            if action == 'queue' and set(command) == {'action'}:
                from .queue_monitor import snapshot_queue
                snapshot = snapshot_queue(self._queue.root)
                for job in snapshot['jobs']:
                    entry = self._active.get(job['job_id'])
                    job['attempt_id'] = entry[0] if entry else None
                    job['cancellation_requested'] = entry[1].is_set() if entry else False
                snapshot['scope'] = 'owned_queue_monitor'
                return snapshot
            if action == 'cancel' and set(command) == {'action', 'job_id', 'attempt_id', 'approved'}:
                if command['approved'] is not True:
                    raise ValueError('Explicit cancellation approval required')
                _job_path(self._queue.root, command['job_id'])
                entry = self._active.get(command['job_id'])
                if entry is None or command['attempt_id'] != entry[0]:
                    raise ValueError('Inactive or stale execution attempt')
                entry[1].set()
                return {'job_id': command['job_id'], 'cancellation_requested': True,
                        'shutdown_confirmed': False, 'generation_ready': False}
            if action == 'priority' and set(command) == {'action', 'job_id', 'expected_priority', 'new_priority', 'approved'}:
                return reprioritise(self._queue, command['job_id'], expected_priority=command['expected_priority'],
                                    new_priority=command['new_priority'], approved=command['approved'])
            raise ValueError('Unknown or malformed control command')
