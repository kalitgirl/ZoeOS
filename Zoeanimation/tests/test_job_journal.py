import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from Zoeanimation import job_journal as journal


@unittest.skipUnless(os.name == "posix", "POSIX lease required")
class JournalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.output = self.root / "result.mp4"
        self.work = self.root / ".zoe-animation-fixture"
        self.work.mkdir()
        self.report = {"scope": "executor_wall_time_and_artifact", "generation_ready": False,
                       "artifact_bytes": 7, "artifact_sha256": hashlib.sha256(b"fixture").hexdigest()}

    def inspect(self):
        return journal.inspect_job(self.root, "test")

    def run_job(self, callback):
        with patch.object(journal, "run_isolated", side_effect=callback):
            return journal.run_recoverable(None, self.output, journal_root=self.root, job_id="test")

    def test_completed_and_duplicate_job(self):
        def run(*args, _journal_event, **kwargs):
            _journal_event("staging", self.work, None)
            self.assertEqual(self.inspect()["status"], "active")
            _journal_event("prepared", self.work, self.report)
            self.output.write_bytes(b"fixture")
            return {"status": "completed"}
        self.run_job(run)
        self.assertEqual(self.inspect()["status"], "completed")
        with self.assertRaises(FileExistsError):
            self.run_job(run)
        self.output.write_bytes(b"changed")
        self.assertEqual(self.inspect()["status"], "output_unverified")

    def test_interrupted_staging_is_reported_not_deleted(self):
        def run(*args, _journal_event, **kwargs):
            _journal_event("staging", self.work, None)
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.run_job(run)
        report = self.inspect()
        self.assertEqual(report["status"], "interrupted")
        self.assertTrue(report["staging_present"])
        self.assertTrue(self.work.exists())
        self.assertFalse(report["automatic_retry"])

    def test_crash_between_publication_and_completion(self):
        def run(*args, _journal_event, **kwargs):
            _journal_event("staging", self.work, None)
            _journal_event("prepared", self.work, self.report)
            self.output.write_bytes(b"fixture")
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.run_job(run)
        report = self.inspect()
        self.assertEqual(report["status"], "publication_uncertain")
        self.assertTrue(report["output_matches_record"])

    def test_cancelled_record(self):
        self.run_job(lambda *a, **kw: {"status": "cancelled"})
        self.assertEqual(self.inspect()["status"], "cancelled")

    def test_failure_record(self):
        def run(*args, **kwargs):
            raise RuntimeError("fixture")
        with self.assertRaises(RuntimeError):
            self.run_job(run)
        self.assertEqual(self.inspect()["status"], "failed")
