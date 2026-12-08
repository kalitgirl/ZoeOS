import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from Zoeanimation import job_journal
from Zoeanimation.adapters.wan_animate_2.request import WanAnimate2Request, prepare_request
from Zoeanimation.checkpoint_selection import CheckpointSelection
from Zoeanimation.component_inventory import REQUIRED
from Zoeanimation.generation_queue import GenerationQueue
from Zoeanimation.resource_budget import Budget, Configuration, Inventory
from Zoeanimation.reviewed_component_loader import ComponentReview
from Zoeanimation.worker_evidence import workload_fingerprint


@unittest.skipUnless(os.name == "posix", "POSIX journal required")
class QueueClaimTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.queue = GenerationQueue(self.root)
        image, video = self.root / "ref.png", self.root / "drive.mp4"
        image.write_bytes(b"image")
        video.write_bytes(b"video")
        self.request = WanAnimate2Request(image, video, "fixture", width=64, height=64, segment_frame_length=5)
        plan = prepare_request(self.request)
        self.checkpoint = CheckpointSelection(str(self.root), plan.model_id, "a"*40, "/manifest", "b"*64)
        self.review = ComponentReview("c"*64, "fixture", "fixture", REQUIRED, True, True)
        self.config = Configuration(plan.adapter_id, self.checkpoint.revision, "cpu", "fp32", 64, 64, 5, "none")
        self.budget = Budget(self.config, "fixture", 0, 100, 0, 20)
        self.inventory = Inventory("cpu", frozenset({"fp32"}), None, 200, 100)
        for name in ("first", "second"):
            self.queue.enqueue(name, self.root / (name + ".mp4"), workload_fingerprint(plan), self.config)

    def claim(self, name="first"):
        return self.queue.claim_next(name, [self.budget], self.inventory, approved=True)

    def dispatch(self, token, **overrides):
        args = dict(checkpoint=self.checkpoint, external_components={}, component_review=self.review,
                    budget=self.budget, inventory=self.inventory, confirm_model_load=True)
        args.update(overrides)
        return self.queue.dispatch_claim("first", token, self.request, **args)

    def test_concurrent_claim_single_winner(self):
        barrier = Barrier(2)
        def contender():
            q = GenerationQueue(self.root)
            barrier.wait(timeout=5)
            return q.claim_next("first", [self.budget], self.inventory, approved=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(contender) for _ in range(2)]
            tokens = [f.result(timeout=10) for f in futures]
        self.assertEqual(sum(t is not None for t in tokens), 1)
        self.assertIsNone(self.claim("second"))

    def test_claim_persists_and_release_requires_token(self):
        token = self.claim()
        self.queue = GenerationQueue(self.root)
        self.assertTrue(self.queue.review_schedule([self.budget], self.inventory)["exclusive_slot_occupied"])
        self.assertFalse(self.queue.release_unstarted("first", "wrong"))
        self.assertTrue(self.queue.release_unstarted("first", token))
        self.assertIsNotNone(self.claim())

    def test_claim_requires_explicit_approval_and_priority(self):
        with self.assertRaises(ValueError):
            self.queue.claim_next("first", [self.budget], self.inventory)
        self.assertIsNone(self.claim("second"))

    def test_dispatch_rechecks_workload_and_resources(self):
        token = self.claim()
        with patch.object(job_journal, "run_recoverable") as run:
            with self.assertRaisesRegex(ValueError, "resource"):
                self.dispatch(token, inventory=replace(self.inventory, free_ram_bytes=1))
            self.request.reference_image.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "workload"):
                self.dispatch(token)
            run.assert_not_called()
        self.assertTrue(self.queue.release_unstarted("first", token))

    def test_terminal_dispatch_releases_slot(self):
        token = self.claim()
        with patch.object(job_journal, "run_isolated", return_value={"status": "cancelled"}) as run:
            result = self.dispatch(token)
            self.assertEqual(result["status"], "cancelled")
            self.assertEqual(run.call_args.kwargs["device"], "cpu")
            self.assertTrue(run.call_args.kwargs["confirm_model_load"])
        self.assertIsNotNone(self.claim("second"))
        with self.assertRaises(ValueError):
            self.dispatch(token)

    def test_interrupted_dispatch_keeps_slot(self):
        token = self.claim()
        with patch.object(job_journal, "run_isolated", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.dispatch(token)
        self.queue = GenerationQueue(self.root)
        self.assertIsNone(self.claim("second"))
        self.assertFalse(self.queue.release_unstarted("first", token))
        with self.assertRaises(ValueError):
            self.queue.release_finished("first", token, processes_stopped=True)
