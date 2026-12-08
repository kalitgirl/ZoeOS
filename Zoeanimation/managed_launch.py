"""One session-owned execution coordinator; no automatic starts or retries."""
import secrets
from threading import Event, RLock, Thread
from time import monotonic

from .job_journal import _job_path


class ManagedLaunch:
    def __init__(self, owner):
        self.owner = owner
        self._lock = RLock()
        self._closed = False
        self._review = None
        self._thread = None
        self._cancel = None
        self._receipt = None

    def preflight(self, job_id, *, approved=False):
        with self._lock:
            if self._closed or self._active():
                raise ValueError('Managed execution unavailable')
            self._review = None
        result = self.owner.launch.inspect(job_id, approved=approved)
        with self._lock:
            if not self._closed and not self._active() and result['status'] == 'preflight_passed':
                self._review = (job_id, result['approval_sha256'], monotonic()+120)
        return result

    def _active(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, job_id, digest, *, approved=False):
        if approved is not True:
            raise ValueError('Explicit execution approval required')
        _job_path(self.owner.queue.root, job_id)
        with self._lock:
            review = self._review
            if (self._closed or self._active() or review is None or review[:2] != (job_id,digest)
                    or monotonic() > review[2]):
                raise ValueError('Fresh matching preflight required')
            self._review = None
            event = Event()
            self._cancel = event
            receipt = {'scope':'managed_launch_receipt', 'job_id':job_id, 'launch_id':secrets.token_hex(16),
                       'status':'accepted', 'outcome':None, 'cancellation_requested':False,
                       'generation_ready':False}
            self._receipt = receipt
            self._thread = Thread(target=self._run, args=(job_id,digest,event), name='zoe-reviewed-launch', daemon=True)
            try:
                self._thread.start()
            except BaseException:
                receipt.update(status='finished', outcome='execution_uncertain')
                raise
            return dict(receipt)

    def _run(self, job_id, digest, event):
        outcome = 'execution_uncertain'
        try:
            report = self.owner.launch.execute(job_id, approval_sha256=digest, confirm_model_load=True, cancel=event)
            status = report.get('status')
            if status in ('completed','failed','cancelled','timed_out','blocked','not_selected','cancelled_before_dispatch'):
                outcome = status
        except Exception:
            pass  # Durable journal/claim remains authoritative after any uncertainty.
        finally:
            with self._lock:
                self._receipt.update(status='finished', outcome=outcome, cancellation_requested=event.is_set())

    def inspect(self):
        with self._lock:
            receipt = dict(self._receipt) if self._receipt else None
            if receipt is not None:
                receipt['cancellation_requested'] = self._cancel.is_set()
            return {'scope':'managed_launch_status', 'receipt':receipt, 'generation_ready':False}

    def cancel(self, job_id, launch_id, *, approved=False):
        if approved is not True:
            raise ValueError('Explicit cancellation approval required')
        with self._lock:
            if not self._active() or self._receipt['status'] != 'accepted' or (job_id,launch_id) != (self._receipt['job_id'],self._receipt['launch_id']):
                raise ValueError('Inactive or stale managed launch')
            self._cancel.set()
            return dict(self._receipt, cancellation_requested=True)

    def close(self, *, timeout=5):
        """Cancel owned execution, wait boundedly; never release uncertain claims."""
        with self._lock:
            self._closed = True
            self._review = None
            thread = self._thread
            if self._cancel is not None and self._active():
                self._cancel.set()
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
        return thread is None or not thread.is_alive()
