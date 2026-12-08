from dataclasses import replace
from types import SimpleNamespace
import unittest

from Zoeanimation.generation_profiles import GenerationProfile, profile_digest, approve_profile, prepare_profile_submission, recover_submission
from Zoeanimation.generation_queue import GenerationQueue
from Zoeanimation.resource_budget import Budget, Configuration, Inventory
from Zoeanimation.runtime_selection import RuntimeSelection
from Zoeanimation.reviewed_submission import submit_reviewed
from Zoeanimation.tests import test_reviewed_worker_integration as fixture


class GenerationProfileTests(unittest.TestCase):
    setUp = fixture.ReviewedWorkerIntegrationTests.setUp
    snapshot = fixture.ReviewedWorkerIntegrationTests.snapshot

    def setup_profile(self):
        owner = SimpleNamespace(queue=GenerationQueue(self.root))
        budget = Budget(Configuration('wan_animate_2', self.primary.revision, 'cpu', 'fp32', 64, 64, 5, 'none'), 'fixture', 0, 100, 0, 20)
        profile = GenerationProfile('fixture', 'distilled', 24, 10, self.primary, tuple(self.external.items()), self.review, RuntimeSelection('cpu','fp32'), budget)
        return owner, profile

    def prepare(self, owner, profile):
        return prepare_profile_submission(owner, profile, job_id='reviewed', output=self.output,
                                          reference_image=self.request.reference_image, driving_video=self.request.driving_video, prompt='fixture')

    def approved(self):
        owner, profile = self.setup_profile()
        approve_profile(owner, profile, expected_sha256=profile_digest(profile), approved=True)
        return owner, profile

    def test_fixed_profile_and_separate_job_approval(self):
        owner, profile = self.setup_profile()
        with self.assertRaises(ValueError):
            self.prepare(owner, profile)
        with self.assertRaises(ValueError):
            approve_profile(owner, profile, expected_sha256=profile_digest(profile))
        approve_profile(owner, profile, expected_sha256=profile_digest(profile), approved=True)
        owner = SimpleNamespace(queue=GenerationQueue(self.root))
        submission, report = self.prepare(owner, profile)
        self.assertEqual(submission.request.width, 64)
        self.assertEqual(submission.request.num_inference_steps, 10)
        self.assertFalse(report['generation_ready'])
        with self.assertRaises(ValueError):
            submit_reviewed(owner, submission, approval_sha256=report['approval_sha256'])

    def test_changed_profile_or_invalid_budget_rejected(self):
        owner, profile = self.approved()
        with self.assertRaisesRegex(ValueError, 'profile approval'):
            self.prepare(owner, replace(profile, steps=11))
        with self.assertRaisesRegex(ValueError, 'budget'):
            profile_digest(replace(profile, budget=replace(profile.budget, ram_bytes=True)))
        with self.assertRaises(ValueError):
            profile_digest(replace(profile, fps=True))

    def test_component_bytes_rechecked(self):
        owner, profile = self.approved()
        folder = self.root / 'models--Other--encoder' / 'snapshots' / ('b'*40)
        (folder / 'text_encoder/config.json').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.prepare(owner, profile)

    def test_recovery_rebinds_exact_submission_only(self):
        owner, profile = self.approved()
        submission, report = self.prepare(owner, profile)
        digest = report['approval_sha256']
        with self.assertRaises(ValueError):
            recover_submission(owner, submission, approval_sha256=digest)
        submit_reviewed(owner, submission, approval_sha256=digest, approved=True)
        owner = SimpleNamespace(queue=GenerationQueue(self.root))
        result = recover_submission(owner, submission, approval_sha256=digest)
        self.assertEqual(result['status'], 'approval_matched')
        self.assertFalse(result['automatic_resume'])
        submission.request.reference_image.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'changed'):
            recover_submission(owner, submission, approval_sha256=digest)

    def test_claimed_and_journalled_recovery_needs_review(self):
        owner, profile = self.approved()
        submission, report = self.prepare(owner, profile)
        digest = report['approval_sha256']
        submit_reviewed(owner, submission, approval_sha256=digest, approved=True)
        token = owner.queue.claim_next('reviewed', [profile.budget], Inventory('cpu', frozenset({'fp32'}), None, 200, 100), approved=True)
        self.assertIsNotNone(token)
        self.assertEqual(recover_submission(owner, submission, approval_sha256=digest)['status'], 'needs_recovery_review')
        self.assertTrue(owner.queue.release_unstarted('reviewed', token))
        (self.root / 'reviewed').mkdir()
        self.assertEqual(recover_submission(owner, submission, approval_sha256=digest)['status'], 'needs_recovery_review')
