import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from Zoeanimation.job_progress import ProgressWriter, read_stage
from Zoeanimation.progress_resources import sample_resources, validated_sample


class ProgressResourceTests(unittest.TestCase):
    def test_cpu_sample_is_measured(self):
        sample = sample_resources()
        self.assertEqual(sample['scope'], 'worker_stage_boundary')
        self.assertGreaterEqual(sample['cpu_time_ns'], 0)
        self.assertIsNone(sample['torch_allocated_bytes'])
        self.assertEqual(validated_sample(sample), sample)

    def test_cuda_selected_device_only(self):
        torch = Mock()
        torch.cuda.current_device.return_value = 2
        torch.cuda.memory_allocated.return_value = 512
        self.assertEqual(sample_resources(torch, backend='cuda', device_index=2)['torch_allocated_bytes'], 512)
        torch.cuda.memory_allocated.assert_called_once_with(2)
        self.assertIsNone(sample_resources(torch, backend='cuda', device_index=1)['torch_allocated_bytes'])

    def test_snapshot_sample_and_invalid_values(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            writer = ProgressWriter(work)
            writer.resource_sampler = sample_resources
            writer.mark('inference')
            snapshot = read_stage(work)
            self.assertIsNotNone(snapshot['resources']['cpu_time_ns'])
            path = work / 'progress.json'
            raw = json.loads(path.read_text())
            raw['resources']['rss_bytes'] = True
            path.write_text(json.dumps(raw))
            self.assertNotIn('resources', read_stage(work))
            self.assertEqual(read_stage(work)['stage'], 'inference')

    def test_sampler_error_does_not_abort_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            writer = ProgressWriter(Path(directory))
            writer.resource_sampler = Mock(side_effect=RuntimeError('fixture'))
            writer.mark('inference')
            self.assertNotIn('resources', read_stage(Path(directory)))
