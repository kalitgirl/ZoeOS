import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch

from Zoeanimation import job_journal
from Zoeanimation.generation_queue import GenerationQueue
from Zoeanimation.resource_budget import Configuration, Budget, Inventory


@unittest.skipUnless(os.name == "posix", "POSIX journal required")
class QueueTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.queue = GenerationQueue(self.root)
        self.config = Configuration("wan", "a" * 40, "cpu", "fp32", 64, 64, 5, "none")
        self.budget = Budget(self.config, "fixture", 0, 100, 0, 20)
        self.inventory = Inventory("cpu", frozenset({"fp32"}), None, 200, 100)

    def add(self, name, **kwargs):
        self.queue.enqueue(name, self.root / (name + ".mp4"), "b" * 64, self.config, **kwargs)

    def review(self, budgets=None):
        return self.queue.review_schedule([self.budget] if budgets is None else budgets, self.inventory)

    def fail(self, name):
        with patch.object(job_journal, "run_isolated", return_value={"status": "failed"}):
            job_journal.run_recoverable(None, self.root / (name + ".mp4"), journal_root=self.root, job_id=name)

    def test_persists_and_prioritises_fifo(self):
        self.add("low", priority=0)
        self.add("first", priority=5)
        self.add("second", priority=5)
        self.queue = GenerationQueue(self.root)
        result = self.review()
        self.assertEqual([j["job_id"] for j in result["jobs"]], ["first", "second", "low"])
        self.assertEqual(result["candidate_job_id"], "first")
        self.assertFalse(result["resources_reserved"])
        self.assertFalse(result["generation_ready"])

    def test_duplicate_id_and_output(self):
        self.add("one")
        with self.assertRaises(sqlite3.IntegrityError):
            self.add("one")
        with self.assertRaises(sqlite3.IntegrityError):
            self.queue.enqueue("two", self.root / "one.mp4", "b"*64, self.config)

    def test_resources_unknown_or_insufficient(self):
        self.add("one")
        self.assertIsNone(self.review([])["candidate_job_id"])
        self.assertIsNone(self.review([replace(self.budget, ram_bytes=300)])["candidate_job_id"])

    def test_retry_approval_and_new_id(self):
        self.add("one")
        self.fail("one")
        with self.assertRaises(ValueError):
            self.queue.approve_retry("one", "retry")
        self.queue.approve_retry("one", "retry", approved=True)
        self.assertEqual(self.review()["candidate_job_id"], "retry")
        with self.assertRaises(sqlite3.IntegrityError):
            self.queue.approve_retry("one", "retry2", approved=True)

    def test_existing_output_blocks_retry(self):
        self.add("one")
        self.fail("one")
        (self.root / "one.mp4").write_bytes(b"existing")
        with self.assertRaises(ValueError):
            self.queue.approve_retry("one", "retry", approved=True)
        self.assertIsNone(self.review()["candidate_job_id"])

    def test_retry_rechecks_record(self):
        self.add("one")
        self.fail("one")
        self.queue.approve_retry("one", "retry", approved=True)
        (self.root / "one" / "record.json").unlink()
        self.assertIsNone(self.review()["candidate_job_id"])

    def test_unknown_and_active_prior_not_retryable(self):
        self.add("one")
        with self.assertRaises(FileNotFoundError):
            self.queue.approve_retry("one", "retry", approved=True)
        def run(*args, **kwargs):
            with self.assertRaises(ValueError):
                self.queue.approve_retry("one", "retry", approved=True)
            self.assertIsNone(self.review()["candidate_job_id"])
            return {"status": "cancelled"}
        with patch.object(job_journal, "run_isolated", side_effect=run):
            job_journal.run_recoverable(None, self.root / "one.mp4", journal_root=self.root, job_id="one")
