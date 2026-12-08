import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from zoeos_integration.research_asr_shutdown import shutdown_application, shutdown_research


class ShutdownTests(unittest.TestCase):
    def setUp(self):
        self.r = SimpleNamespace(_lock=threading.Lock())

    def test_unattached_and_repeated(self):
        shutdown_research(self.r)
        shutdown_research(self.r)
        self.assertTrue(self.r._research_asr_shutdown)

    def test_detach_outside_lock(self):
        def detach(**kwargs):
            self.assertEqual(kwargs, {'owner_authorized': True})
            self.assertTrue(self.r._research_asr_shutdown)
            self.assertTrue(self.r._lock.acquire(blocking=False))
            try:
                self.r._research_asr_host = None
            finally:
                self.r._lock.release()
            return True
        self.r._research_asr_host = Mock(detach=detach)
        shutdown_research(self.r)
        self.assertIsNone(self.r._research_asr_host)

    def test_incomplete_is_not_success(self):
        host = Mock()
        host.detach.return_value = False
        self.r._research_asr_host = host
        with self.assertRaisesRegex(RuntimeError, 'cleanup_incomplete'):
            shutdown_research(self.r)
        self.assertIs(self.r._research_asr_host, host)
        host.detach.side_effect = lambda **kw: setattr(self.r, '_research_asr_host', None)
        shutdown_research(self.r)

    def test_failure_keeps_slot_and_runs_other_closers(self):
        host = Mock()
        host.detach.side_effect = OSError('close failed')
        self.r._research_asr_host = host
        calls = []
        with self.assertRaises(OSError):
            shutdown_application(self.r, lambda: calls.append(1), lambda: calls.append(2))
        self.assertEqual(calls, [1, 2])
        self.assertIs(self.r._research_asr_host, host)
        self.assertTrue(self.r._research_asr_shutdown)

    def test_later_cleanup_failure_does_not_skip_remaining(self):
        calls = []
        def fail():
            calls.append(1)
            raise ValueError('other cleanup')
        with self.assertRaises(ValueError):
            shutdown_application(self.r, fail, lambda: calls.append(2))
        self.assertEqual(calls, [1, 2])
        self.assertTrue(self.r._research_asr_shutdown)
