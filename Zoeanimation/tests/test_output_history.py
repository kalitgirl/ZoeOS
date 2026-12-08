import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from Zoeanimation import job_journal
from Zoeanimation.job_control import JobControlSession
from Zoeanimation.output_history import history, retrieve_video
from Zoeanimation.tests import test_generation_claim as fixture, test_control_http


class OutputHistoryTests(unittest.TestCase):
    setUp = fixture.QueueClaimTests.setUp
    start = test_control_http.ControlHTTPTests.start
    post = test_control_http.ControlHTTPTests.post

    def completed(self, job_id='first', output=None):
        output = output or self.root / (job_id+'.mp4')
        data = b'fixture video'
        def run(request, path, *, _journal_event, **kwargs):
            path.write_bytes(data)
            _journal_event('prepared', self.root / '.zoe-animation-fixture', {
                'scope':'executor_wall_time_and_artifact','generation_ready':False,
                'artifact_bytes':len(data),'artifact_sha256':hashlib.sha256(data).hexdigest()})
            return {'status':'completed'}
        with patch.object(job_journal,'run_isolated',side_effect=run):
            job_journal.run_recoverable(None,output,journal_root=self.root,job_id=job_id)
        return output

    def test_history_pagination_and_no_hashing(self):
        self.completed()
        with patch('Zoeanimation.output_history.inspect_job') as inspect:
            page = history(self.queue,limit=1)
            self.assertEqual(page['items'][0]['job_id'],'second')
            next_page = history(self.queue,before_seq=page['next_before_seq'],limit=1)
            self.assertEqual(next_page['items'][0]['recorded_status'],'completed')
            self.assertFalse(next_page['content_integrity_verified'])
            self.assertIsNone(next_page['next_before_seq'])
            inspect.assert_not_called()
        with self.assertRaises(ValueError):
            history(self.queue,before_seq=True)

    def test_retrieval_and_tampering(self):
        output = self.completed()
        value = retrieve_video(self.queue,'first')
        self.assertEqual(value['path'],str(output))
        self.assertEqual(value['artifact_sha256'],hashlib.sha256(output.read_bytes()).hexdigest())
        self.assertTrue(value['content_integrity_verified'])
        self.assertFalse(value['continuous_integrity_verified'])
        output.write_bytes(b'changed bytes')
        with self.assertRaises(ValueError):
            retrieve_video(self.queue,'first')
        with self.assertRaises((ValueError,OSError)):
            retrieve_video(self.queue,'second')

    def test_output_mismatch_and_link_refused(self):
        output = self.completed()
        record = self.root/'first'/'record.json'
        data = json.loads(record.read_text())
        data['output'] = str(self.root/'second.mp4')
        record.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            retrieve_video(self.queue,'first')
        data['output'] = str(output)
        record.write_text(json.dumps(data))
        output.rename(self.root/'other.mp4')
        output.symlink_to(self.root/'other.mp4')
        with self.assertRaises(ValueError):
            retrieve_video(self.queue,'first')

    def test_authenticated_read_only_transport(self):
        output = self.completed()
        self.start(JobControlSession(self.queue))
        command = dict(action='retrieve_video',job_id='first')
        self.assertEqual(self.post(command,token='wrong')[0],401)
        self.assertEqual(self.post(dict(command,path=str(output)))[0],400)
        self.assertEqual(self.post(dict(command,job_id='../outside'))[0],400)
        code, body = self.post(command)
        self.assertEqual(code,200)
        self.assertTrue(body['result']['content_integrity_verified'])
        self.assertEqual(self.post(dict(action='generation_history',before_seq=None))[0],200)


class PublishedVideoTests(unittest.TestCase):
    from Zoeanimation.tests import test_launch_review as launch_fixture
    setUp = launch_fixture.LaunchReviewTests.setUp
    snapshot = launch_fixture.LaunchReviewTests.snapshot
    setup_profile = launch_fixture.LaunchReviewTests.setup_profile
    approved = launch_fixture.LaunchReviewTests.approved
    prepare = launch_fixture.LaunchReviewTests.prepare
    queued = launch_fixture.LaunchReviewTests.queued
    diagnostic = launch_fixture.LaunchReviewTests.diagnostic

    def test_guarded_published_video_retrieval_after_restart(self):
        from Zoeanimation.owned_queue import OwnedQueue
        self.launch_fixture.LaunchReviewTests.test_guarded_worker_completion_and_replay(self)
        owner = OwnedQueue(self.root)
        result = retrieve_video(owner.queue,'media')
        self.assertEqual(result['artifact_sha256'],hashlib.sha256(self.output.read_bytes()).hexdigest())
        self.assertEqual(result['artifact_bytes'],self.output.stat().st_size)
        self.assertEqual(history(owner.queue)['items'][0]['recorded_status'],'completed')
