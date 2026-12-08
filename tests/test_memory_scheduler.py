import unittest
from threading import RLock
from unittest.mock import Mock, patch
from zoeos_integration.memory_scheduler import MemoryScheduler


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.controller = Mock()
        self.controller.lock = RLock()
        self.scheduler = MemoryScheduler(self.controller, clock=lambda: 10)
        self.idle = dict(activity="idle", microphone_active=False,
                         speech_active=False, task_active=False)

    @patch("zoeos_integration.memory_scheduler.prepare_slice")
    def test_busy(self, prepare):
        for key in ("microphone_active", "speech_active", "task_active"):
            self.assertEqual(self.scheduler.tick(**{**self.idle,key:True})["status"],"busy")
        prepare.assert_not_called()

    @patch("zoeos_integration.memory_scheduler.prepare_slice", return_value={"prepared":1})
    def test_idle_and_cooldown(self, prepare):
        self.assertEqual(self.scheduler.tick(**self.idle)["status"],"prepared")
        self.assertEqual(self.scheduler.tick(**self.idle)["status"],"cooldown")
        prepare.assert_called_once()

    def test_disabled(self):
        self.controller.encoder = None
        self.assertEqual(self.scheduler.tick(**self.idle)["status"],"disabled")
