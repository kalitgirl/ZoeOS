"""Trusted host attachment for the optional reviewed generation scheduler."""
from pathlib import Path

from .generation_queue import GenerationQueue
from .job_control import JobControlSession
from .job_journal import _job_path
from .media_handover import MediaHandover
from .native_handover import NativeHandover
from .launch_review import LaunchReview
from .managed_launch import ManagedLaunch


class OwnedQueue:
    def __init__(self, root: Path):
        _job_path(root, 'validation')
        self.queue = GenerationQueue(root)
        self.media = MediaHandover(self)
        self.native_handover = NativeHandover(self)
        self.launch = LaunchReview(self)
        self.managed = ManagedLaunch(self)
        self.session = JobControlSession(self.queue, media_handover=self.media, native_handover=self.native_handover, launch_review=self.launch, managed_launch=self.managed)

    def attach(self, server):
        if server.server_address[0] != '127.0.0.1' or getattr(server, 'animation_job_control', None) is not None:
            raise ValueError('Expected unattached IPv4 loopback host')
        server.animation_job_control = self.session

    def dispatch_claim(self, *args, **kwargs):
        return self.queue.dispatch_claim(*args, control_session=self.session, **kwargs)

    def dispatch_batch(self, *args, **kwargs):
        from .batch_dispatch import dispatch_batch
        return dispatch_batch(self.queue, *args, control_session=self.session, **kwargs)
