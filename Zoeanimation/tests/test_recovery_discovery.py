import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from Zoeanimation import job_journal as journal


@unittest.skipUnless(os.name == "posix", "POSIX lease required")
class RecoveryDiscoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.journal = self.root / "journal"
        self.journal.mkdir(mode=0o700)
        self.output = self.root / "result.mp4"
        self.work = self.root / ".zoe-animation-recorded"
        self.work.mkdir()
        self.unmatched = self.root / ".zoe-animation-unmatched"
        self.unmatched.mkdir()

    def discover(self, **kwargs):
        return journal.discover_recovery(self.journal, self.root, **kwargs)

    def interrupted_job(self):
        def run(*args, _journal_event, **kwargs):
            _journal_event("staging", self.work, None)
            raise KeyboardInterrupt
        with patch.object(journal, "run_isolated", side_effect=run), self.assertRaises(KeyboardInterrupt):
            journal.run_recoverable(None, self.output, journal_root=self.journal, job_id="test")

    def test_discovery_preserves_all_staging(self):
        self.interrupted_job()
        report = self.discover()
        self.assertEqual(report["jobs"][0]["status"], "interrupted")
        rows = {r["path"]: r for r in report["staging"]}
        self.assertEqual(rows[str(self.work)]["association"], "recorded")
        self.assertEqual(rows[str(self.unmatched)]["association"], "not_matched_to_visible_record")
        self.assertTrue(all(not r["safe_to_delete"] for r in rows.values()))
        self.assertFalse(report["automatic_cleanup"])
        self.assertTrue(self.work.exists() and self.unmatched.exists())

    def test_active_lease_never_marks_staging_safe(self):
        def run(*args, _journal_event, **kwargs):
            _journal_event("staging", self.work, None)
            report = self.discover()
            self.assertEqual(report["jobs"][0]["status"], "active")
            self.assertTrue(report["active_or_uncertain_jobs"])
            self.assertTrue(all(not r["safe_to_delete"] for r in report["staging"]))
            return {"status": "cancelled"}
        with patch.object(journal, "run_isolated", side_effect=run):
            journal.run_recoverable(None, self.output, journal_root=self.journal, job_id="test")

    def test_links_and_non_directories_ignored(self):
        (self.root / ".zoe-animation-link").symlink_to(self.work, target_is_directory=True)
        (self.root / ".zoe-animation-file").touch()
        (self.journal / "linked").symlink_to(self.work, target_is_directory=True)
        self.assertEqual(len(self.discover()["staging"]), 2)
        self.assertEqual(self.discover()["jobs"], [])

    def test_fifo_lease_is_not_opened_blocking(self):
        job = self.journal / "damaged"
        job.mkdir(mode=0o700)
        os.mkfifo(job / "lease")
        report = self.discover()
        self.assertEqual(report["jobs"][0]["status"], "needs_review")
        self.assertTrue(report["active_or_uncertain_jobs"])

    def test_bounded_scan_refuses_partial_inventory(self):
        with self.assertRaisesRegex(ValueError, "limit exceeded"):
            self.discover(max_entries=1)
        self.assertTrue(self.work.exists())
