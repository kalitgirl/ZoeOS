import unittest
from threading import Event, Thread
from zoeos_integration.chat_lifecycle import ChatGate, single_chat, cancelled_reply, valid_request_id

A='a'*32
B='b'*32

class CancellationTests(unittest.TestCase):
    def test_target_only(self):
        g=ChatGate(); self.assertTrue(g.enter(A))
        self.assertFalse(g.cancel(B)); self.assertFalse(g.cancelled())
        self.assertTrue(g.cancel(A)); self.assertTrue(g.seal()); g.leave()
        self.assertTrue(g.enter(B)); self.assertFalse(g.cancel(A)); self.assertFalse(g.seal()); g.leave()

    def test_completion_wins(self):
        g=ChatGate(); g.enter(A)
        self.assertFalse(g.seal()); self.assertFalse(g.cancel(A)); g.leave()

    def test_cancel_does_not_release_busy_gate(self):
        g=ChatGate(); g.enter(A); g.cancel(A)
        self.assertFalse(g.enter(B)); self.assertTrue(g.seal()); g.leave()
        self.assertTrue(g.enter(B)); g.leave()

    def test_invalid_and_absent_ids(self):
        g=ChatGate(); g.enter(None)
        for item in (None, '', A.upper(), A+'x', []):
            self.assertFalse(valid_request_id(item)); self.assertFalse(g.cancel(item))
        self.assertFalse(g.seal()); g.leave()

    def test_concurrent_cancel_and_completion(self):
        g=ChatGate(); g.enter(A); started=Event(); release=Event(); result=[]
        def finish():
            started.set(); release.wait(2); result.append(g.seal()); g.leave()
        t=Thread(target=finish); t.start()
        try:
            self.assertTrue(started.wait(1)); self.assertTrue(g.cancel(A))
        finally:
            release.set(); t.join(3)
        self.assertEqual(result,[True]); self.assertFalse(g.cancel(A))

    def test_wrapper_owner_boundary(self):
        class Fake:
            def __init__(self): self._chat_gate=ChatGate()
            @single_chat
            def chat(self,text,**kw): return self._chat_gate.cancel(A)
        f=Fake()
        self.assertFalse(f.chat('test',request_id=A,owner_authorized=False))
        self.assertTrue(f.chat('test',request_id=A,owner_authorized=True))

    def test_neutral_result(self):
        r=cancelled_reply(); self.assertTrue(r['discarded_reply']); self.assertTrue(r['memory_command'])
        self.assertNotIn('execution_receipt',r); self.assertIn('may still have run',r['message'])

if __name__=='__main__': unittest.main()
