from dataclasses import replace
import subprocess
import sys
from Zoeanimation import isolated_worker as worker
import unittest
from unittest.mock import patch

from Zoeanimation import job_journal
from Zoeanimation.owned_queue import OwnedQueue
from Zoeanimation.resource_budget import Budget, Configuration, Inventory
from Zoeanimation.runtime_selection import RuntimeSelection
from Zoeanimation.reviewed_submission import ReviewedSubmission, inspect_submission, submit_reviewed, dispatch_reviewed
from Zoeanimation.tests import test_reviewed_worker_integration as fixture


class ReviewedSubmissionTests(unittest.TestCase):
    setUp = fixture.ReviewedWorkerIntegrationTests.setUp
    snapshot = fixture.ReviewedWorkerIntegrationTests.snapshot

    def setup_submission(self):
        owner = OwnedQueue(self.root)
        config = Configuration('wan_animate_2', self.primary.revision, 'cpu', 'fp32', 64, 64, 5, 'none')
        budget = Budget(config, 'fixture', 0, 100, 0, 20)
        submission = ReviewedSubmission('reviewed', self.output, self.request, self.primary,
                                        tuple(self.external.items()), self.review, RuntimeSelection('cpu','fp32'), budget)
        digest = inspect_submission(owner, submission)['approval_sha256']
        inventory = Inventory('cpu', frozenset({'fp32'}), None, 200, 100)
        return owner, submission, digest, inventory

    def test_approved_submission_and_owned_cancellation(self):
        owner, submission, digest, inventory = self.setup_submission()
        self.assertEqual(submit_reviewed(owner, submission, approval_sha256=digest, approved=True)['status'], 'queued')
        owner = OwnedQueue(self.root)  # durable approval survives reconstruction
        def run(*args, **kwargs):
            key = owner.session.owner_credential()
            target = owner.session.request(key, {'action':'inspect'})['jobs'][0]
            owner.session.request(key, dict(action='cancel',job_id='reviewed',attempt_id=target['attempt_id'],approved=True))
            self.assertTrue(kwargs['cancel'].is_set())
            return {'status':'cancelled'}
        with patch.object(job_journal, 'run_isolated', side_effect=run):
            result = dispatch_reviewed(owner, submission, approval_sha256=digest, inventory=inventory, confirm_model_load=True)
        self.assertEqual(result['status'], 'cancelled')
        self.assertEqual(owner.session.request(owner.session.owner_credential(), {'action':'queue'})['jobs'][0]['status'], 'cancelled')

    def test_changed_workload_and_review_rejected(self):
        owner, submission, digest, inventory = self.setup_submission()
        submit_reviewed(owner, submission, approval_sha256=digest, approved=True)
        self.request.reference_image.write_bytes(b'changed')
        with patch.object(job_journal, 'run_isolated') as run:
            with self.assertRaisesRegex(ValueError, 'changed'):
                dispatch_reviewed(owner, submission, approval_sha256=digest, inventory=inventory, confirm_model_load=True)
            with self.assertRaisesRegex(ValueError, 'lock mismatch'):
                inspect_submission(owner, replace(submission, review=replace(self.review, lock_sha256='0'*64)))
            run.assert_not_called()

    def test_consent_and_durable_binding(self):
        owner, submission, digest, inventory = self.setup_submission()
        with self.assertRaises(ValueError):
            submit_reviewed(owner, submission, approval_sha256=digest)
        with self.assertRaisesRegex(ValueError, 'No matching'):
            dispatch_reviewed(owner, submission, approval_sha256=digest, inventory=inventory, confirm_model_load=True)
        submit_reviewed(owner, submission, approval_sha256=digest, approved=True)
        changed = replace(submission, budget=replace(submission.budget, ram_bytes=101))
        new_digest = inspect_submission(owner, changed)['approval_sha256']
        with self.assertRaisesRegex(ValueError, 'No matching'):
            dispatch_reviewed(owner, changed, approval_sha256=new_digest, inventory=inventory, confirm_model_load=True)
        with self.assertRaises(ValueError):
            dispatch_reviewed(owner, submission, approval_sha256=digest, inventory=inventory)

    def test_uncertain_failure_retains_slot(self):
        owner, submission, digest, inventory = self.setup_submission()
        submit_reviewed(owner, submission, approval_sha256=digest, approved=True)
        with patch.object(job_journal, 'run_isolated', side_effect=RuntimeError('fixture')):
            with self.assertRaises(RuntimeError):
                dispatch_reviewed(owner, submission, approval_sha256=digest, inventory=inventory, confirm_model_load=True)
        self.assertTrue(owner.queue.review_schedule([submission.budget], inventory)['exclusive_slot_occupied'])

    def test_guarded_subprocess_and_verified_artifact(self):
        owner, submission, digest, inventory = self.setup_submission()
        submit_reviewed(owner, submission, approval_sha256=digest, approved=True)
        real_popen = subprocess.Popen
        processes = []
        def spawn(command, **options):
            separator = command.index("--")
            proc = real_popen(command[:separator+1] + [
                sys.executable, "-m", "Zoeanimation.tests.test_reviewed_worker_integration",
                "--fixture", *command[-2:], str(self.video), str(self.marker), "success"], **options)
            processes.append(proc)
            return proc
        with patch.object(worker.subprocess, "Popen", side_effect=spawn):
            result = dispatch_reviewed(owner, submission, approval_sha256=digest, inventory=inventory,
                                       confirm_model_load=True, timeout=20)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['telemetry']['execution_identity']['decoded_frames'], 5)
        self.assertTrue(processes and all(p.poll() is not None for p in processes))
        self.assertTrue(self.output.is_file())
        self.assertEqual(list(self.root.glob('.zoe-animation-*')), [])
        self.assertFalse(owner.queue.review_schedule([submission.budget], inventory)['exclusive_slot_occupied'])
