import unittest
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

    def prepare_accelerator(self, backend):
        config = replace(self.config, backend=backend, precision='fp16')
        self.budget = replace(self.budget, configuration=config, vram_bytes=50 if backend != 'mps' else 0)
        self.inventory = Inventory(backend, frozenset({'fp16'}), 100 if backend != 'mps' else None, 200, 100)
        index = None if backend == 'mps' else 0
        runtime = RuntimeSelection(backend, 'fp16', index)
        self.queue.enqueue('accelerator', self.root / 'accelerator.mp4', workload_fingerprint(prepare_request(self.request)), config)
        token = self.queue.claim_next('accelerator', [self.budget], self.inventory, approved=True)
        self.assertIsNotNone(token)
        host = HostInventoryReport(self.inventory, str(self.root), index, ())
        return token, runtime, host

    def dispatch_accelerator(self, token, runtime, host):
        return self.queue.dispatch_claim('accelerator', token, self.request, checkpoint=self.checkpoint,
            external_components={}, component_review=self.review, budget=self.budget, inventory=self.inventory,
            confirm_model_load=True, runtime_selection=runtime, host_report=host)

    def test_accelerator_mapping(self):
        token, runtime, host = self.prepare_accelerator('rocm')
        with patch.object(job_journal, 'run_isolated', return_value={'status': 'cancelled'}) as run:
            self.assertEqual(self.dispatch_accelerator(token, runtime, host)['status'], 'cancelled')
            self.assertEqual(run.call_args.kwargs['device'], 'cuda')
            self.assertEqual(run.call_args.kwargs['runtime_selection'], runtime)

    def test_inventory_must_match(self):
        token, runtime, host = self.prepare_accelerator('cuda')
        with patch.object(job_journal, 'run_isolated') as run:
            for wrong in (None, replace(host, device_index=1), replace(host, inventory=replace(self.inventory, free_ram_bytes=300))):
                with self.assertRaisesRegex(ValueError, 'matching inventory'):
                    self.dispatch_accelerator(token, runtime, wrong)
            run.assert_not_called()
        self.assertEqual(self.queue.inspect_claim()['status'], 'unstarted_claim')

    def test_metal_has_no_gpu_index(self):
        token, runtime, host = self.prepare_accelerator('mps')
        with patch.object(job_journal, 'run_isolated', return_value={'status': 'cancelled'}) as run:
            self.dispatch_accelerator(token, runtime, host)
            self.assertEqual(run.call_args.kwargs['device'], 'mps')
