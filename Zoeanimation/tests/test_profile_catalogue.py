import json
from contextlib import closing
from dataclasses import replace
import unittest

from Zoeanimation.generation_profiles import approve_profile, profile_digest
from Zoeanimation.job_control import JobControlSession
from Zoeanimation.profile_catalogue import inspect_catalogue
from Zoeanimation.tests import test_generation_profiles as fixtures


class ProfileCatalogueTests(unittest.TestCase):
    setUp = fixtures.GenerationProfileTests.setUp
    snapshot = fixtures.GenerationProfileTests.snapshot
    setup_profile = fixtures.GenerationProfileTests.setup_profile

    def test_approval_creates_metadata_only_projection(self):
        owner, profile = self.setup_profile()
        self.assertEqual(inspect_catalogue(owner.queue)['profiles'], [])
        digest = profile_digest(profile)
        approve_profile(owner, profile, expected_sha256=digest, approved=True)
        result = inspect_catalogue(owner.queue)
        self.assertEqual(result['profiles'][0], {'profile_id':'fixture','approval_sha256':digest,
            'preset':'distilled','width':64,'height':64,'frames':5,'fps':24,'steps':10,
            'backend':'cpu','precision':'fp32','device_index':None})
        self.assertNotIn(str(self.root), repr(result))
        self.assertFalse(result['generation_ready'])

    def test_legacy_requires_exact_explicit_backfill(self):
        owner, profile = self.setup_profile()
        digest = profile_digest(profile)
        with closing(owner.queue._connect()) as db, db:
            db.execute('CREATE TABLE approved_generation_profile (profile_id TEXT PRIMARY KEY, digest TEXT NOT NULL)')
            db.execute('INSERT INTO approved_generation_profile VALUES (?,?)', (profile.profile_id, digest))
        before = inspect_catalogue(owner.queue)
        self.assertTrue(before['legacy_profiles_present'])
        self.assertEqual(before['profiles'], [])
        changed = replace(profile, steps=11)
        with self.assertRaises(ValueError):
            approve_profile(owner, changed, expected_sha256=profile_digest(changed), approved=True)
        with self.assertRaises(ValueError):
            approve_profile(owner, profile, expected_sha256=digest)
        approve_profile(owner, profile, expected_sha256=digest, approved=True)
        self.assertFalse(inspect_catalogue(owner.queue)['legacy_profiles_present'])
        self.assertEqual(len(inspect_catalogue(owner.queue)['profiles']), 1)

    def test_bounded_catalogue_and_authentication(self):
        owner, profile = self.setup_profile()
        for name in ('a','b'):
            candidate = replace(profile, profile_id=name)
            approve_profile(owner, candidate, expected_sha256=profile_digest(candidate), approved=True)
        result = inspect_catalogue(owner.queue, limit=1)
        self.assertTrue(result['truncated'])
        self.assertEqual(result['profiles'][0]['profile_id'], 'a')
        session = JobControlSession(owner.queue)
        with self.assertRaises(PermissionError):
            session.request('wrong', {'action':'profiles'})
        key = session.owner_credential()
        self.assertEqual(len(session.request(key, {'action':'profiles'})['profiles']), 2)
        with self.assertRaises(ValueError):
            session.request(key, {'action':'profiles','path':'/tmp'})

    def test_corrupt_summary_fails_closed(self):
        owner, profile = self.setup_profile()
        approve_profile(owner, profile, expected_sha256=profile_digest(profile), approved=True)
        with closing(owner.queue._connect()) as db, db:
            summary = json.loads(db.execute('SELECT summary FROM approved_profile_summary').fetchone()[0])
            summary['width'] = True
            db.execute('UPDATE approved_profile_summary SET summary=?', (json.dumps(summary),))
        with self.assertRaises(ValueError):
            inspect_catalogue(owner.queue)
