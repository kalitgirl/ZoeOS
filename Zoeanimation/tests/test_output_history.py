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

    def test_library_search_metadata_and_no_hashing(self):
        from Zoeanimation.output_history import search_library
        self.completed()
        with patch('Zoeanimation.output_history.inspect_job') as inspect:
            page = search_library(self.queue, query='FIRST')
            self.assertEqual([item['job_id'] for item in page['items']], ['first'])
            self.assertEqual(page['items'][0]['requested_metadata']['width'], 64)
            self.assertEqual(page['items'][0]['requested_metadata']['model_revision'], self.config.model_revision)
            self.assertFalse(page['content_integrity_verified'])
            self.assertEqual(search_library(self.queue, query='cpu')['items'][0]['job_id'], 'first')
            self.assertEqual(search_library(self.queue, query='second')['items'], [])
            self.assertEqual(search_library(self.queue, query='second', completed_only=False)['items'][0]['job_id'], 'second')
            inspect.assert_not_called()

    def test_library_sparse_cursor_and_literal_search(self):
        from Zoeanimation.output_history import search_library
        from contextlib import closing
        with closing(self.queue._connect()) as db, db:
            config = db.execute("SELECT configuration FROM jobs WHERE job_id='first'").fetchone()[0]
            db.executemany("INSERT INTO jobs(job_id,output,workload,configuration,priority) VALUES(?,?,?,?,?)",
                           [(f'older-test-{i}', str(self.root/f'older-test-{i}.mp4'), 'a'*64, config, 0)
                            for i in range(205)])
        self.completed()
        first = search_library(self.queue, query='first')
        self.assertEqual(first['items'], [])
        self.assertEqual(first['scanned_count'], 200)
        self.assertIsNotNone(first['next_before_seq'])
        second = search_library(self.queue, query='first', before_seq=first['next_before_seq'])
        self.assertEqual([item['job_id'] for item in second['items']], ['first'])
        self.assertIsNone(second['next_before_seq'])
        self.assertEqual(search_library(self.queue, query='%', completed_only=False)['items'], [])
        with self.assertRaises(ValueError):
            search_library(self.queue, completed_only=1)
        with self.assertRaises(ValueError):
            search_library(self.queue, query='x'*257)
        with self.assertRaises(ValueError):
            search_library(self.queue, before_seq=True)

    def test_library_owner_transport(self):
        self.completed()
        self.start(JobControlSession(self.queue))
        command = dict(action='animation_library', query='first', completed_only=True, before_seq=None)
        self.assertEqual(self.post(command, token='wrong')[0], 401)
        self.assertEqual(self.post(dict(command, path=str(self.root)))[0], 400)
        status, body = self.post(command)
        self.assertEqual(status, 200)
        self.assertEqual(body['result']['scope'], 'owned_animation_library')
        self.assertEqual(body['result']['items'][0]['job_id'], 'first')

    def test_preview_catalogue_restart_and_tamper(self):
        import base64
        from contextlib import closing
        from Zoeanimation.generation_queue import GenerationQueue
        from Zoeanimation.playback_snapshot import prepare_playback
        from Zoeanimation.playback_leases import release_playback
        from Zoeanimation.preview_catalogue import preview_catalogue
        output = self.completed()
        original = output.read_bytes()
        receipt = prepare_playback(self.queue, 'first', lease=True)
        lease = receipt['lease_id']
        # Synthetic JPEG framing only: native ImageIO decoding is a separate test.
        jpeg = b'\xff\xd8fixture\xff\xd9'
        payload = dict(duration=1.2,width=64,height=64,nominal_fps=24,
                       embedded_creation_seconds=None,jpeg=base64.b64encode(jpeg).decode(),
                       thumbnail_sha256=hashlib.sha256(jpeg).hexdigest())
        self.assertIsNone(preview_catalogue(self.queue, lease)['preview'])
        self.assertTrue(preview_catalogue(self.queue, lease, payload=payload)['stored'])
        restarted = GenerationQueue(self.root)
        self.assertEqual(preview_catalogue(restarted, lease)['preview'], payload)
        with self.assertRaises(ValueError):
            preview_catalogue(restarted, lease, payload=dict(payload, thumbnail_sha256='a'*64))
        with closing(restarted._connect()) as db, db:
            db.execute("UPDATE animation_preview_catalogue SET payload_sha256=?", ('0'*64,))
        self.assertIsNone(preview_catalogue(restarted, lease)['preview'])
        self.assertTrue(preview_catalogue(restarted, lease, payload=payload)['stored'])
        self.assertTrue(release_playback(restarted, lease, approved=True)['released'])
        with self.assertRaises(ValueError):
            preview_catalogue(restarted, lease)
        new = prepare_playback(restarted, 'first', lease=True)
        self.assertEqual(preview_catalogue(restarted, new['lease_id'])['preview'], payload)
        output.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            preview_catalogue(restarted, new['lease_id'])
        self.assertEqual(Path(new['path']).read_bytes(), original)

    def test_known_lease_status_reconciles_lost_release(self):
        from Zoeanimation.playback_snapshot import prepare_playback
        from Zoeanimation.playback_leases import inspect_playback_lease, release_playback, inspect_lease_recovery
        output = self.completed()
        initial = output.read_bytes()
        first = prepare_playback(self.queue, 'first', lease=True)
        other = prepare_playback(self.queue, 'first', lease=True)
        key = (first['lease_id'], first['job_id'], first['artifact_sha256'], first['format'])
        before = inspect_lease_recovery(self.queue)
        active = inspect_playback_lease(self.queue, *key)
        self.assertTrue(active['active'])
        self.assertFalse(active['viewers_stopped_verified'])
        self.assertFalse(active['automatic_release'])
        self.assertNotIn('lease_id', active)
        self.assertEqual(inspect_lease_recovery(self.queue), before)
        with self.assertRaises(ValueError):
            inspect_playback_lease(self.queue, key[0], key[1], '0'*64, key[3])
        with self.assertRaises(ValueError):
            inspect_playback_lease(self.queue, 'invalid', *key[1:])
        self.start(JobControlSession(self.queue))
        command = dict(action='inspect_playback_lease',lease_id=key[0],job_id=key[1],
                       artifact_sha256=key[2],format=key[3])
        self.assertEqual(self.post(command, token='wrong')[0],401)
        status, body = self.post(command)
        self.assertEqual(status,200)
        self.assertTrue(body['result']['active'])
        release_playback(self.queue, key[0], approved=True)
        # Simulate a lost release receipt, then reconcile by exact token.
        self.assertFalse(inspect_playback_lease(self.queue, *key)['active'])
        self.assertTrue(inspect_playback_lease(self.queue, other['lease_id'], *key[1:])['active'])
        self.assertEqual(inspect_lease_recovery(self.queue)['count'],1)
        self.assertEqual(output.read_bytes(), initial)
        self.assertEqual(Path(other['path']).read_bytes(), initial)

    def test_combined_playback_preview_avoids_extra_verification(self):
        import base64
        import sqlite3
        from Zoeanimation import playback_snapshot, preview_catalogue
        from Zoeanimation.playback_leases import release_playback
        output = self.completed()
        original = output.read_bytes()
        initial = playback_snapshot.prepare_playback(self.queue, 'first', lease=True)
        jpeg = b'\xff\xd8fixture\xff\xd9'
        payload = dict(duration=1.2,width=64,height=64,nominal_fps=24,
                       embedded_creation_seconds=None,jpeg=base64.b64encode(jpeg).decode(),
                       thumbnail_sha256=hashlib.sha256(jpeg).hexdigest())
        preview_catalogue.preview_catalogue(self.queue, initial['lease_id'], payload=payload)
        release_playback(self.queue, initial['lease_id'], approved=True)
        with patch.object(playback_snapshot, 'retrieve_video', wraps=playback_snapshot.retrieve_video) as original_check, \
             patch.object(playback_snapshot, 'verify_staged_artifact', wraps=playback_snapshot.verify_staged_artifact) as copy_check, \
             patch.object(preview_catalogue, '_identity', side_effect=AssertionError('redundant verification')):
            result = playback_snapshot.prepare_playback(self.queue, 'first', lease=True, include_preview=True)
            self.assertEqual(result['saved_preview'], payload)
            self.assertEqual(original_check.call_count, 1)
            self.assertEqual(copy_check.call_count, 1)
        release_playback(self.queue, result['lease_id'], approved=True)
        with patch.object(preview_catalogue, 'read_after_verified_acquisition', side_effect=sqlite3.OperationalError('busy')):
            result = playback_snapshot.prepare_playback(self.queue, 'first', lease=True, include_preview=True)
            self.assertIsNone(result['saved_preview'])
            self.assertTrue(release_playback(self.queue, result['lease_id'], approved=True)['released'])
        with self.assertRaises(ValueError):
            playback_snapshot.prepare_playback(self.queue, 'first', include_preview=True)
        self.assertEqual(output.read_bytes(), original)
        self.start(JobControlSession(self.queue))
        command = dict(action='acquire_playback',job_id='first',include_preview=True)
        self.assertEqual(self.post(command,token='wrong')[0],401)
        self.assertEqual(self.post(dict(command,include_preview=1))[0],400)
        status, body = self.post(command)
        self.assertEqual(status,200)
        self.assertEqual(body['result']['saved_preview'],payload)
        output.write_bytes(b'tampered')
        with self.assertRaises(ValueError):
            playback_snapshot.prepare_playback(self.queue,'first',lease=True,include_preview=True)

    def test_catalogue_inspection_and_reviewed_removal(self):
        import base64
        from contextlib import closing
        from Zoeanimation.playback_snapshot import prepare_playback
        from Zoeanimation.playback_leases import inspect_lease_recovery
        from Zoeanimation.preview_catalogue import (preview_catalogue, inspect_catalogue,
                                                      remove_catalogue_preview)
        output = self.completed()
        original = output.read_bytes()
        receipt = prepare_playback(self.queue, 'first', lease=True)
        lease = receipt['lease_id']
        key = (receipt['artifact_sha256'], receipt['format'], receipt['artifact_bytes'])
        jpeg = b'\xff\xd8fixture\xff\xd9'
        payload = dict(duration=1.2,width=64,height=64,nominal_fps=24,
                       embedded_creation_seconds=None,jpeg=base64.b64encode(jpeg).decode(),
                       thumbnail_sha256=hashlib.sha256(jpeg).hexdigest())
        empty = inspect_catalogue(self.queue)
        self.assertEqual(empty['count'], 0)
        preview_catalogue(self.queue, lease, payload=payload)
        review = inspect_catalogue(self.queue)
        self.assertEqual(review['count'], 1)
        self.assertTrue(review['entries'][0]['payload_integrity_valid'])
        self.assertGreater(review['payload_bytes'], 0)
        self.assertFalse(review['source_integrity_verified'])
        with self.assertRaises(ValueError):
            remove_catalogue_preview(self.queue, *key, review['snapshot_sha256'])
        with self.assertRaises(ValueError):
            remove_catalogue_preview(self.queue, *key, empty['snapshot_sha256'], approved=True)
        # Change the bytes but not their stored hash; review must still become stale.
        with closing(self.queue._connect()) as db, db:
            db.execute("UPDATE animation_preview_catalogue SET payload=replace(payload, '1.2', '1.3')")
        damaged = inspect_catalogue(self.queue)
        self.assertFalse(damaged['entries'][0]['payload_integrity_valid'])
        self.assertNotEqual(damaged['snapshot_sha256'], review['snapshot_sha256'])
        with self.assertRaises(ValueError):
            remove_catalogue_preview(self.queue, *key, review['snapshot_sha256'], approved=True)
        leases_before = inspect_lease_recovery(self.queue)
        result = remove_catalogue_preview(self.queue, *key, damaged['snapshot_sha256'], approved=True)
        self.assertTrue(result['removed'])
        self.assertFalse(result['files_deleted'])
        self.assertEqual(inspect_catalogue(self.queue)['count'], 0)
        self.assertEqual(inspect_lease_recovery(self.queue), leases_before)
        self.assertEqual(output.read_bytes(), original)
        self.assertEqual(Path(receipt['path']).read_bytes(), original)

    def test_recorded_completion_and_legacy_unknown(self):
        self.completed()
        record_path = self.root/'first'/'record.json'
        record = json.loads(record_path.read_text())
        self.assertGreater(record['started_unix_ns'], 0)
        self.assertGreater(record['completed_unix_ns'], 0)
        self.assertEqual(retrieve_video(self.queue,'first')['completed_unix_ns'], record['completed_unix_ns'])
        del record['completed_unix_ns']
        record_path.write_text(json.dumps(record))
        self.assertIsNone(retrieve_video(self.queue,'first')['completed_unix_ns'])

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

    def test_published_animation_lifecycle_across_restart(self):
        import base64
        import tempfile
        from Zoeanimation.owned_queue import OwnedQueue
        from Zoeanimation.output_history import search_library
        from Zoeanimation.playback_snapshot import prepare_playback
        from Zoeanimation.playback_leases import (inspect_playback_lease, release_playback,
            inspect_lease_recovery, recover_abandoned_leases)
        from Zoeanimation.preview_catalogue import preview_catalogue, inspect_catalogue
        from Zoeanimation.output_management import export_video, inspect_cache

        # Existing subprocess integration fixture exercises guarded publication;
        # it does not load a real generation model.
        self.launch_fixture.LaunchReviewTests.test_guarded_worker_completion_and_replay(self)
        original = self.output.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        owner = OwnedQueue(self.root)
        page = search_library(owner.queue, query='media')
        self.assertEqual([item['job_id'] for item in page['items']], ['media'])
        self.assertGreater(page['items'][0]['completed_unix_ns'], 0)
        self.assertFalse(page['content_integrity_verified'])
        first = prepare_playback(owner.queue,'media',lease=True,include_preview=True)
        self.assertEqual(first['artifact_sha256'],digest)
        self.assertIsNone(first['saved_preview'])
        self.assertEqual(Path(first['path']).read_bytes(),original)

        # Synthetic JPEG framing tests persistence, not ImageIO decoding.
        jpeg = b'\xff\xd8fixture\xff\xd9'
        payload = dict(duration=None,width=None,height=None,nominal_fps=None,
                       embedded_creation_seconds=None,jpeg=base64.b64encode(jpeg).decode(),
                       thumbnail_sha256=hashlib.sha256(jpeg).hexdigest())
        self.assertTrue(preview_catalogue(owner.queue,first['lease_id'],payload=payload)['stored'])
        self.assertTrue(release_playback(owner.queue,first['lease_id'],approved=True)['released'])

        owner = OwnedQueue(self.root)
        restored = prepare_playback(owner.queue,'media',lease=True,include_preview=True)
        self.assertEqual(restored['saved_preview'],payload)
        self.assertEqual(restored['path'],first['path'])
        self.assertEqual(inspect_catalogue(owner.queue)['count'],1)
        self.assertFalse(inspect_playback_lease(owner.queue,first['lease_id'],'media',digest,'mp4')['active'])
        self.assertTrue(inspect_playback_lease(owner.queue,restored['lease_id'],'media',digest,'mp4')['active'])

        with tempfile.TemporaryDirectory() as outside:
            destination = Path(outside).resolve()/'export.mp4'
            receipt = export_video(owner.queue,'media',destination,approved=True,expected_sha256=digest)
            self.assertEqual(receipt['artifact_sha256'],digest)
            self.assertEqual(receipt['artifact_bytes'],len(original))
            self.assertEqual(destination.read_bytes(),original)
            with self.assertRaises(ValueError):
                export_video(owner.queue,'media',destination,approved=True,expected_sha256=digest)
            with self.assertRaises(ValueError):
                export_video(owner.queue,'media',destination.with_name('wrong.mp4'),approved=True,expected_sha256='0'*64)
            self.assertEqual(destination.read_bytes(),original)

        # Simulate an interrupted client with a retained lease. Trusted-host
        # recovery requires external confirmation and the exact reviewed inventory.
        review = inspect_lease_recovery(owner.queue)
        self.assertEqual(review['count'],1)
        with self.assertRaises(ValueError):
            recover_abandoned_leases(owner.queue,review['snapshot_sha256'],approved=True)
        recovery = recover_abandoned_leases(owner.queue,review['snapshot_sha256'],
                                           approved=True,all_viewers_stopped=True)
        self.assertEqual(recovery['released_count'],1)
        self.assertFalse(recovery['files_deleted'])
        self.assertEqual(inspect_cache(owner.queue)['active_leases'],0)
        self.assertEqual(inspect_cache(owner.queue)['count'],1)
        self.assertEqual(self.output.read_bytes(),original)
        self.assertEqual(Path(restored['path']).read_bytes(),original)
        self.assertEqual(inspect_catalogue(owner.queue)['count'],1)
