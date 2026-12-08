import os
import threading
import time
import unittest

from modules.ZoeVoiceGen.voxlock_asr_process import Supervisor


class FakeSession:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def transcribe(self, path):
        if path == 'slow':
            time.sleep(10)
        if path == 'fail':
            raise RuntimeError('decode failure')
        return {'pid': os.getpid(), 'recognized_words': 1}


def factory():
    return FakeSession()


class ProcessTests(unittest.TestCase):
    def test_reuse_and_close(self):
        with Supervisor(factory) as s:
            a = s.transcribe('first')
            b = s.transcribe('second')
            self.assertEqual(a['result']['pid'], b['result']['pid'])
            self.assertNotEqual(a['result']['pid'], os.getpid())
            self.assertEqual((a['request_id'], b['request_id']), (1, 2))
            self.assertFalse(b['production_ready'])
        with self.assertRaisesRegex(RuntimeError, 'supervisor_closed'):
            s.transcribe('third')

    def test_timeout_and_restart(self):
        with Supervisor(factory) as s:
            a = s.transcribe('first')
            with self.assertRaises(TimeoutError):
                s.transcribe('slow', timeout=.1)
            b = s.transcribe('next')
            self.assertNotEqual(a['result']['pid'], b['result']['pid'])
            self.assertEqual(b['request_id'], 3)

    def test_cancel_busy_and_restart(self):
        with Supervisor(factory) as s:
            a = s.transcribe('first')
            cancel = threading.Event()
            errors = []
            def run():
                try:
                    s.transcribe('slow', cancel=cancel)
                except Exception as exc:
                    errors.append(exc)
            t = threading.Thread(target=run)
            t.start()
            try:
                deadline = time.monotonic() + 2
                while not s._lock.locked() and time.monotonic() < deadline:
                    time.sleep(.005)
                with self.assertRaisesRegex(RuntimeError, 'worker_busy'):
                    s.transcribe('busy')
            finally:
                cancel.set()
                t.join(3)
            self.assertFalse(t.is_alive())
            self.assertIsInstance(errors[0], InterruptedError)
            b = s.transcribe('next')
            self.assertNotEqual(a['result']['pid'], b['result']['pid'])

    def test_failure_and_restart(self):
        with Supervisor(factory) as s:
            a = s.transcribe('first')
            with self.assertRaises((EOFError, RuntimeError)):
                s.transcribe('fail')
            b = s.transcribe('next')
            self.assertNotEqual(a['result']['pid'], b['result']['pid'])

    def test_pre_cancel_and_invalid_timeout(self):
        with Supervisor(factory) as s:
            cancel = threading.Event()
            cancel.set()
            with self.assertRaises(InterruptedError):
                s.transcribe('first', cancel=cancel)
            for timeout in (0, -1, float('nan'), True, 301):
                with self.assertRaises(ValueError):
                    s.transcribe('first', timeout=timeout)
            self.assertIsNone(s._process)
            self.assertEqual(s.transcribe('first')['request_id'], 1)
