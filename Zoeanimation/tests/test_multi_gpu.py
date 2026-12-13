import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from time import monotonic_ns

from Zoeanimation.generation_queue import GenerationQueue
from Zoeanimation.host_inventory import HostInventoryReport
from Zoeanimation.multi_gpu import GPUCandidate, reserve_batch, inspect_batch, release_batch
from Zoeanimation.resource_budget import Inventory
from Zoeanimation.runtime_selection import RuntimeSelection
from Zoeanimation.tests import test_generation_claim
from Zoeanimation.worker_evidence import workload_fingerprint
from Zoeanimation.adapters.wan_animate_2.request import prepare_request


class MultiGPUTests(unittest.TestCase):
    setUp = test_generation_claim.QueueClaimTests.setUp

    def candidate(self, name, index, *, ram=100, storage=20, uuid=None):
        config = replace(self.config, backend='cuda', precision='fp16')
        budget = replace(self.budget, configuration=config, vram_bytes=50, ram_bytes=ram, working_bytes=storage)
        inv = Inventory('cuda', frozenset({'fp16'}), 100, 200, 100)
        selection = RuntimeSelection('cuda', 'fp16', index)
        host = HostInventoryReport(inv, str(self.root), index, ())
        self.queue.enqueue(name, self.root / (name + '.mp4'), workload_fingerprint(prepare_request(self.request)), config)
        return GPUCandidate(name, budget, {'scope':'device_bound_diagnostic', 'status':'selected_precision_diagnostic_passed',
            'selection':selection, 'host':host, 'device_uuid':uuid or f'{index+1:08x}-1234-1234-1234-123456789abc',
            'torch_version':'fixture', 'observed_monotonic_ns':monotonic_ns()})

    def test_persistent_atomic_batch_and_legacy_exclusion(self):
        a, b = self.candidate('gpu_a', 0), self.candidate('gpu_b', 1)
        token = reserve_batch(self.queue, [a,b], approved=True)
        self.queue = GenerationQueue(self.root)
        report = inspect_batch(self.queue)
        self.assertEqual(len(report['reservations']), 2)
        self.assertNotIn(token, repr(report))
        self.assertFalse(report['dispatch_enabled'])
        self.assertIsNone(self.queue.claim_next('first', [self.budget], self.inventory, approved=True))
        self.assertEqual(release_batch(self.queue, 'wrong', approved=True), 0)
        self.assertEqual(release_batch(self.queue, token, approved=True), 2)
        self.assertIsNotNone(self.queue.claim_next('first', [self.budget], self.inventory, approved=True))

    def test_ram_overcommit(self):
        a, b = self.candidate('gpu_a', 0, ram=101), self.candidate('gpu_b', 1)
        with self.assertRaisesRegex(ValueError, 'Aggregate RAM'):
            reserve_batch(self.queue, [a,b], approved=True)
        self.assertEqual(inspect_batch(self.queue)['reservations'], [])

    def test_storage_overcommit(self):
        a, b = self.candidate('gpu_a', 0, storage=51), self.candidate('gpu_b', 1, storage=50)
        with self.assertRaisesRegex(ValueError, 'Aggregate storage'):
            reserve_batch(self.queue, [a,b], approved=True)
        self.assertEqual(inspect_batch(self.queue)['reservations'], [])

    def test_gpu_uuid_conflict(self):
        a = self.candidate('gpu_a', 0)
        b = self.candidate('gpu_b', 1, uuid=a.diagnostic['device_uuid'])
        with self.assertRaisesRegex(ValueError, 'GPU conflict'):
            reserve_batch(self.queue, [a,b], approved=True)

    def test_legacy_claim_blocks_batch(self):
        a = self.candidate('gpu_a', 0)
        self.queue.claim_next('first', [self.budget], self.inventory, approved=True)
        with self.assertRaisesRegex(ValueError, 'Existing'):
            reserve_batch(self.queue, [a], approved=True)

    def test_concurrent_batches_one_winner(self):
        a,b = self.candidate('gpu_a', 0),self.candidate('gpu_b', 1)
        barrier = Barrier(2)
        def contend(candidate):
            q = GenerationQueue(self.root)
            barrier.wait(timeout=5)
            try:
                return reserve_batch(q, [candidate], approved=True)
            except ValueError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(contend, [a,b]))
        self.assertEqual(sum(r is not None for r in results), 1)
