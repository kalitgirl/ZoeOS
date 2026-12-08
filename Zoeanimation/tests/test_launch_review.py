import subprocess
import sys
import unittest
from unittest.mock import patch

from Zoeanimation import isolated_worker as worker, job_journal
from Zoeanimation.host_inventory import HostInventoryReport
from Zoeanimation.owned_queue import OwnedQueue
from Zoeanimation.resource_budget import Inventory
from Zoeanimation.tests import test_media_handover as fixture


class LaunchReviewTests(unittest.TestCase):
    setUp = fixture.MediaHandoverTests.setUp
    snapshot = fixture.MediaHandoverTests.snapshot
    setup_profile = fixture.MediaHandoverTests.setup_profile
    approved = fixture.MediaHandoverTests.approved
    prepare = fixture.MediaHandoverTests.prepare
    start = fixture.MediaHandoverTests.start
    post = fixture.MediaHandoverTests.post

    def queued(self):
        owner, profile = self.approved()
        summary, submission = self.prepare(owner, profile)
        owner.media.submit(summary['ticket'], summary['approval_sha256'], approved=True)
        return owner, summary, submission

    def diagnostic(self, ram=200):
        return {'status':'selected_precision_diagnostic_passed',
                'host':HostInventoryReport(Inventory('cpu',frozenset({'fp32'}),None,ram,100),str(self.root),None,())}

    def test_preflight_http_requires_approval_no_launch(self):
        owner, summary, _ = self.queued()
        self.start(owner.session)
        command = dict(action='launch_preflight',job_id='media',approved=True)
        with patch('Zoeanimation.launch_review.metadata.version',return_value='fixture'), patch('Zoeanimation.launch_review.inspect_device',return_value=self.diagnostic()) as probe, patch.object(job_journal,'run_isolated') as run:
            self.assertEqual(self.post(command,token='wrong')[0],401)
            self.assertEqual(self.post(dict(command,approved=False))[0],400)
            probe.assert_not_called()
            status, body = self.post(command)
            self.assertEqual(status,200)
            self.assertEqual(body['result']['status'],'preflight_passed')
            self.assertFalse(body['result']['model_loaded'])
            self.assertEqual(body['result']['approval_sha256'],summary['approval_sha256'])
            run.assert_not_called()
            self.assertEqual(self.post(dict(action='launch',job_id='media',approved=True))[0],400)

    def test_fresh_resource_failure_blocks_execution(self):
        owner, summary, _ = self.queued()
        with patch('Zoeanimation.launch_review.metadata.version',return_value='fixture'), patch('Zoeanimation.launch_review.inspect_device',side_effect=[self.diagnostic(),self.diagnostic(1)]) as probe, patch.object(job_journal,'run_isolated') as run:
            self.assertEqual(owner.launch.inspect('media',approved=True)['status'],'preflight_passed')
            self.assertEqual(owner.launch.execute('media',approval_sha256=summary['approval_sha256'],confirm_model_load=True)['status'],'blocked')
            self.assertEqual(probe.call_count,2)
            run.assert_not_called()

    def test_changed_media_and_restart_fail_closed(self):
        owner, summary, submission = self.queued()
        with self.assertRaisesRegex(ValueError,'recovery required'):
            OwnedQueue(self.root).launch.inspect('media',approved=True)
        submission.request.reference_image.chmod(0o600)
        submission.request.reference_image.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'changed'):
            owner.launch.inspect('media',approved=True)

    def test_versions_and_consent(self):
        owner, summary, _ = self.queued()
        with patch('Zoeanimation.launch_review.metadata.version',return_value='different'), patch('Zoeanimation.launch_review.inspect_device') as probe:
            self.assertEqual(owner.launch.inspect('media',approved=True)['reasons'],['reviewed_runtime_versions_unavailable'])
            with self.assertRaises(ValueError):
                owner.launch.execute('media',approval_sha256=summary['approval_sha256'])
            with self.assertRaises(ValueError):
                owner.launch.execute('media',approval_sha256='0'*64,confirm_model_load=True)
            probe.assert_not_called()

    def test_guarded_worker_completion_and_replay(self):
        owner, summary, _ = self.queued()
        real_popen = subprocess.Popen
        processes = []
        def spawn(command, **options):
            separator = command.index('--')
            proc = real_popen(command[:separator+1] + [sys.executable,'-m','Zoeanimation.tests.test_reviewed_worker_integration','--fixture',*command[-2:],str(self.video),str(self.marker),'success'], **options)
            processes.append(proc)
            return proc
        with patch('Zoeanimation.launch_review.metadata.version',return_value='fixture'), patch('Zoeanimation.launch_review.inspect_device',return_value=self.diagnostic()), patch.object(worker.subprocess,'Popen',side_effect=spawn):
            report = owner.launch.execute('media',approval_sha256=summary['approval_sha256'],confirm_model_load=True,timeout=20)
        self.assertEqual(report['status'],'completed')
        self.assertEqual(report['telemetry']['execution_identity']['decoded_frames'],5)
        self.assertTrue(processes and all(p.poll() is not None for p in processes))
        self.assertTrue(self.output.is_file())
        with self.assertRaisesRegex(ValueError,'recovery required'):
            owner.launch.execute('media',approval_sha256=summary['approval_sha256'],confirm_model_load=True)
