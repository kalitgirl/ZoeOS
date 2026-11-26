"""Runtime-level integration tests; fake provider, real memory and avatar."""
import tempfile
import unittest
from pathlib import Path
from threading import Event, Thread
from zoeos_integration.conversation_memory import Memory
from zoeos_integration.cognitive_session import CognitiveTurn
from zoeos_ui.runtime import ZoeVisualRuntime


class SlowSession:
    def __init__(self):
        self.started = Event()
        self.release = Event()
        self.calls = []

    def respond(self, text, **kwargs):
        self.calls.append(text)
        self.started.set()
        if not self.release.wait(5):
            raise RuntimeError("test timeout")
        return CognitiveTurn(True, "Private response", "celebrate", "happy")

    def health(self):
        return {"ok": True}


class RuntimeLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.memory = Memory(Path(self.temp.name) / "memory")
        self.session = SlowSession()
        self.runtime = ZoeVisualRuntime(memory=self.memory, cognitive_session=self.session)

    def start(self):
        results = []
        thread = Thread(target=lambda: results.append(self.runtime.chat("A private question")),daemon=True)
        thread.start()
        self.addCleanup(thread.join,6)
        self.addCleanup(self.session.release.set)
        self.assertTrue(self.session.started.wait(2))
        return thread, results

    def test_clear_during_reply_discards_content_and_avatar_event(self):
        thread, results = self.start()
        self.assertTrue(self.runtime.chat("/memory clear CONFIRM")["ok"])
        avatar = self.runtime.avatar.current.to_dict()
        self.session.release.set()
        thread.join(3)
        self.assertEqual(len(results),1)
        self.assertTrue(results[0]["discarded_reply"])
        self.assertNotIn("Private response", str(results[0]))
        self.assertEqual(self.runtime.snapshot()["messages"],[])
        self.assertEqual(self.memory.inventory(),{"turns":[],"facts":[]})
        self.assertEqual(self.runtime.avatar.current.to_dict(),avatar)

    def test_busy_prevents_second_provider_call(self):
        thread, results = self.start()
        self.assertEqual(self.runtime.chat("Second request")["error"],"chat_busy")
        self.assertEqual(self.session.calls,["A private question"])
        self.session.release.set()
        thread.join(3)
        self.assertTrue(results[0]["ok"])
        self.assertEqual(len(self.memory.recent()),1)

    def test_unauthorized_clear_cannot_invalidate(self):
        thread, results = self.start()
        result = self.runtime.chat("/memory clear CONFIRM",owner_authorized=False)
        self.assertEqual(result["error"],"owner_session_required")
        self.session.release.set()
        thread.join(3)
        self.assertTrue(results[0]["ok"])

    def test_cancelled_reply_preserves_previous_memory(self):
        self.memory.record("Earlier question","Earlier answer")
        results = []
        request_id = "a"*32
        thread = Thread(target=lambda: results.append(self.runtime.chat(
            "A private question", owner_authorized=True, request_id=request_id)),daemon=True)
        thread.start()
        self.addCleanup(thread.join,6)
        self.addCleanup(self.session.release.set)
        self.assertTrue(self.session.started.wait(2))
        self.assertFalse(self.runtime.cancel_chat(request_id,owner_authorized=False)["ok"])
        self.assertFalse(self.runtime.cancel_chat("b"*32,owner_authorized=True)["ok"])
        self.assertTrue(self.runtime.cancel_chat(request_id,owner_authorized=True)["ok"])
        self.assertEqual(self.runtime.chat("Next request")["error"],"chat_busy")
        avatar=self.runtime.avatar.current.to_dict()
        self.session.release.set()
        thread.join(3)
        self.assertEqual(len(results),1)
        self.assertEqual(results[0]["error"],"chat_cancelled")
        self.assertEqual(self.runtime.avatar.current.to_dict(),avatar)
        self.assertEqual(self.runtime.snapshot()["messages"],[])
        self.assertEqual(self.memory.recent()[0]["assistant"],"Earlier answer")
        self.assertFalse(self.runtime.cancel_chat(request_id,owner_authorized=True)["ok"])

    def test_successful_local_recall_is_text_only(self):
        self.memory.record("Hello","A saved reply")
        self.runtime.memory_model_context = True
        reply=self.runtime.chat("What did you just say?")
        self.assertTrue(reply["memory_command"])
        self.assertIn("A saved reply",reply["message"])
        self.assertEqual(self.session.calls,[])


if __name__ == "__main__":
    unittest.main()
