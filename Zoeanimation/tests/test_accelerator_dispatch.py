import unittest
from time import monotonic_ns
from dataclasses import replace
from unittest.mock import patch

from Zoeanimation import job_journal
from Zoeanimation.host_inventory import HostInventoryReport
from Zoeanimation.resource_budget import Inventory
from Zoeanimation.runtime_selection import RuntimeSelection
from Zoeanimation.tests import test_generation_claim
from Zoeanimation.worker_evidence import workload_fingerprint
from Zoeanimation.adapters.wan_animate_2.request import prepare_request


class AcceleratorDispatchTests(unittest.TestCase):
    setUp = test_generation_claim.QueueClaimTests.setUp
    dispatch = test_generation_claim.QueueClaimTests.dispatch

    def diagnostic(self, runtime, host):
        return {"scope": "device_bound_diagnostic", "status": "selected_precision_diagnostic_passed",
                "selection": runtime, "host": host, "device_uuid": "12345678-1234-1234-1234-123456789abc",
                "torch_version": "fixture", "observed_monotonic_ns": monotonic_ns()}

    def prepare_accelerator(self, backend, index=1):
        config = replace(self.config, backend=backend, precision='fp16')
        self.budget = replace(self.budget, configuration=config, vram_bytes=50 if backend != 'mps' else 0)
        self.inventory = Inventory(backend, frozenset({'fp16'}), 100 if backend != 'mps' else None, 200, 100)
        index = None if backend == 'mps' else index
        runtime = RuntimeSelection(backend, 'fp16', index)
        self.queue.enqueue('accelerator', self.root / 'accelerator.mp4', workload_fingerprint(prepare_request(self.request)), config)
        host = HostInventoryReport(self.inventory, str(self.root), index, ())
        token = self.queue.claim_next('accelerator', [self.budget], self.inventory, approved=True,
                                     device_report=self.diagnostic(runtime, host) if index is not None else None)
        self.assertIsNotNone(token)
        return token, runtime, host

    def dispatch_accelerator(self, token, runtime, host, diagnostic=None):
        return self.queue.dispatch_claim('accelerator', token, self.request, checkpoint=self.checkpoint,
            external_components={}, component_review=self.review, budget=self.budget, inventory=self.inventory,
            confirm_model_load=True, runtime_selection=runtime, host_report=host,
            device_report=diagnostic if diagnostic is not None else self.diagnostic(runtime, host))

    def test_accelerator_mapping(self):
        token, runtime, host = self.prepare_accelerator('rocm')
        with patch.object(job_journal, 'run_isolated', return_value={'status': 'cancelled'}) as run:
            self.assertEqual(self.dispatch_accelerator(token, runtime, host)['status'], 'cancelled')
            self.assertEqual(run.call_args.kwargs['device'], 'cuda')
            self.assertEqual(run.call_args.kwargs['runtime_selection'], runtime)
            self.assertEqual(run.call_args.kwargs['gpu_identity'].device_index, 1)

    def test_inventory_must_match(self):
        token, runtime, host = self.prepare_accelerator('cuda')
        with patch.object(job_journal, 'run_isolated') as run:
            for wrong in (None, replace(host, device_index=0), replace(host, inventory=replace(self.inventory, free_ram_bytes=300))):
                with self.assertRaisesRegex(ValueError, 'Matching GPU diagnostic'):
                    self.dispatch_accelerator(token, runtime, wrong)
            run.assert_not_called()
        self.assertEqual(self.queue.inspect_claim()['status'], 'unstarted_claim')

    def test_metal_has_no_gpu_index(self):
        token, runtime, host = self.prepare_accelerator('mps')
        with patch.object(job_journal, 'run_isolated', return_value={'status': 'cancelled'}) as run:
            self.dispatch_accelerator(token, runtime, host)
            self.assertEqual(run.call_args.kwargs['device'], 'mps')

    def test_binding_persists_and_rejects_changed_uuid(self):
        token, runtime, host = self.prepare_accelerator('cuda')
        from Zoeanimation.generation_queue import GenerationQueue
        self.queue = GenerationQueue(self.root)
        binding = self.queue.inspect_claim()['gpu_binding']
        self.assertEqual(binding['device_index'], 1)
        changed = dict(self.diagnostic(runtime, host), device_uuid='22345678-1234-1234-1234-123456789abc')
        with patch.object(job_journal, 'run_isolated') as run:
            with self.assertRaisesRegex(ValueError, 'GPU identity changed'):
                self.dispatch_accelerator(token, runtime, host, changed)
            run.assert_not_called()
        self.assertTrue(self.queue.release_unstarted('accelerator', token))
        self.assertIsNone(self.queue.inspect_claim()['gpu_binding'])

    def test_stale_diagnostic_rejected(self):
        token, runtime, host = self.prepare_accelerator('cuda')
        stale = dict(self.diagnostic(runtime, host), observed_monotonic_ns=monotonic_ns()-61_000_000_000)
        with self.assertRaisesRegex(ValueError, 'expired'):
            self.dispatch_accelerator(token, runtime, host, stale)
        self.assertEqual(self.queue.inspect_claim()['status'], 'unstarted_claim')
