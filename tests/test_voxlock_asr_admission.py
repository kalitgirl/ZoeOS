import threading
import unittest
from modules.ZoeVoiceGen.voxlock_asr_admission import Admission


class Fake:
    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()
        self.cancel = None
        self.closed = False

    def transcribe(self, path, *, timeout, cancel):
        self.cancel = cancel
        self.started.set()
        if path == 'slow' and not self.release.wait(3):
            raise TimeoutError()
        return {'result': {'recognized_words': 1}}

    def close(self):
        self.closed = True
        self.release.set()


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.worker = Fake()
        self.gate = Admission(self.worker)
        self.addCleanup(self.gate.close)

    def test_current_and_superseded(self):
        g = self.gate.begin()
        a = self.gate.transcribe(g, 'a')['ticket']
        self.assertTrue(self.gate.current(a))
        b = self.gate.transcribe(g, 'b')['ticket']
        self.assertFalse(self.gate.current(a))
        self.assertTrue(self.gate.current(b))
        self.gate.begin()
        self.assertFalse(self.gate.current(b))

    def test_stale_generation(self):
        g = self.gate.begin()
        self.gate.begin()
        with self.assertRaisesRegex(RuntimeError, 'stale_generation'):
            self.gate.transcribe(g, 'a')
        self.assertFalse(self.gate.cancel(g))

    def test_cancel_and_late_reply(self):
        g = self.gate.begin()
        errors = []
        def work():
            try:
                self.gate.transcribe(g, 'slow')
            except Exception as exc:
                errors.append(exc)
        t = threading.Thread(target=work)
        t.start()
        try:
            self.assertTrue(self.worker.started.wait(2))
            with self.assertRaisesRegex(RuntimeError, 'admission_busy'):
                self.gate.transcribe(g, 'b')
            self.assertTrue(self.gate.cancel(g))
            self.assertTrue(self.worker.cancel.is_set())
        finally:
            self.worker.release.set()
            t.join(4)
        self.assertFalse(t.is_alive())
        self.assertIsInstance(errors[0], InterruptedError)
        new = self.gate.begin()
        self.assertTrue(self.gate.current(self.gate.transcribe(new, 'c')['ticket']))

    def test_close(self):
        g = self.gate.begin()
        ticket = self.gate.transcribe(g, 'a')['ticket']
        self.gate.close()
        self.assertTrue(self.worker.closed)
        self.assertFalse(self.gate.current(ticket))
        with self.assertRaises(RuntimeError):
            self.gate.begin()
