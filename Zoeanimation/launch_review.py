"""Explicit trusted-host launch, with fresh preflight and no automatic dispatch."""
from importlib import metadata
from threading import Lock

from .device_inventory import inspect_device
from .generation_profiles import recover_submission
from .job_journal import _job_path
from .media_handover import _verify_media
from .resource_budget import inspect_resources
from .reviewed_submission import dispatch_reviewed


class LaunchReview:
    def __init__(self, owner):
        self.owner = owner
        self._lock = Lock()

    def _preflight(self, job_id):
        _job_path(self.owner.queue.root, job_id)
        entry = self.owner.media.launch_entry(job_id)
        s = entry.submission
        _verify_media(s.request.reference_image, entry.reference_sha256, entry.reference_bytes)
        _verify_media(s.request.driving_video, entry.driving_sha256, entry.driving_bytes)
        recovered = recover_submission(self.owner, s, approval_sha256=entry.approval_sha256)
        if recovered['status'] != 'approval_matched':
            raise ValueError('Job requires recovery review')
        result = {'scope':'owned_launch_preflight', 'job_id':job_id, 'approval_sha256':entry.approval_sha256,
                  'backend':s.runtime.backend, 'precision':s.runtime.precision, 'status':'blocked',
                  'reasons':[], 'generation_ready':False, 'model_loaded':False}
        try:
            versions_match = (metadata.version('diffusers') == s.review.diffusers_version
                              and metadata.version('transformers') == s.review.transformers_version)
        except metadata.PackageNotFoundError:
            versions_match = False
        if not versions_match:
            result['reasons'] = ['reviewed_runtime_versions_unavailable']
            return entry, result, None
        diagnostic = inspect_device(s.output.parent, s.runtime, confirm=True)
        if diagnostic['status'] != 'selected_precision_diagnostic_passed':
            result['reasons'] = ['device_precision_diagnostic_not_passed']
            return entry, result, None
        inventory = diagnostic['host'].inventory
        resources = inspect_resources(s.budget.configuration, s.budget, inventory)
        result['reasons'] = resources['blocked'] + resources['unknown']
        if resources['status'] == 'passed':
            schedule = self.owner.queue.review_schedule([s.budget], inventory)
            if schedule['candidate_job_id'] == job_id:
                result['status'] = 'preflight_passed'
            else:
                result['reasons'] = ['job_not_selected_or_slot_occupied']
        return entry, result, diagnostic

    def inspect(self, job_id, *, approved=False):
        if approved is not True:
            raise ValueError('Explicit hardware probe approval required')
        if not self._lock.acquire(blocking=False):
            raise ValueError('Launch review already active')
        try:
            _, result, _ = self._preflight(job_id)
            return result
        finally:
            self._lock.release()

    def execute(self, job_id, *, approval_sha256, confirm_model_load=False, timeout=3600, cancel=None):
        """Synchronous trusted-host call; not exposed as an HTTP launch command."""
        if confirm_model_load is not True:
            raise ValueError('Explicit model loading consent required')
        if not self._lock.acquire(blocking=False):
            raise ValueError('Launch review already active')
        try:
            entry = self.owner.media.launch_entry(job_id)
            if entry.approval_sha256 != approval_sha256:
                raise ValueError('Launch approval changed')
            entry, result, diagnostic = self._preflight(job_id)
            if result['status'] != 'preflight_passed':
                return result
            if cancel is not None and cancel.is_set():
                return {"job_id":job_id, "status":"cancelled_before_dispatch", "generation_ready":False}
            report = dispatch_reviewed(self.owner, entry.submission, approval_sha256=approval_sha256,
                inventory=diagnostic['host'].inventory, host_report=diagnostic['host'], device_report=diagnostic,
                confirm_model_load=True, timeout=timeout, cancel=cancel)
            if report['status'] in ('completed','failed','cancelled','timed_out'):
                self.owner.media.retire_launch_entry(job_id, entry)
            return report
        finally:
            self._lock.release()
