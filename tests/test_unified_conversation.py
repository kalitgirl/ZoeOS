import unittest
from threading import Thread, Event
from zoeos_integration.chat_lifecycle import single_chat
from zoeos_integration.voice_turn_lifecycle import begin, advance, cancel, invalidate, complete
from zoeos_integration.zoespeech_turn_state import State
import test_voice_turn_lifecycle as fixture


class UnifiedConversationTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.VoiceLifecycleTests()
        self.f.setUp()
        self.r = self.f.r
        self.calls = []
        self.started = Event()
        self.release = Event()
        @single_chat
        def chat(runtime, text, **kwargs):
            self.calls.append(text)
            if text == 'slow':
                self.started.set()
                if not self.release.wait(3):
                    raise RuntimeError('test timeout')
            if text == '/memory clear CONFIRM':
                invalidate(runtime)
            if text == 'raise':
                raise RuntimeError('provider error')
            return {'ok': True}
        self.chat = lambda text, **kwargs: chat(self.r, text, **kwargs)

    def test_voice_blocks_chat_until_complete(self):
        g = self.f.speaking()
        self.assertEqual(self.chat('hello')['error'], 'chat_busy')
        self.assertEqual(self.calls, [])
        self.assertTrue(self.f.finish(g))
        self.assertTrue(self.chat('hello')['ok'])

    def test_chat_blocks_voice_until_return(self):
        result = []
        t = Thread(target=lambda: result.append(self.chat('slow')), daemon=True)
        t.start()
        try:
            self.assertTrue(self.started.wait(1))
            self.assertFalse(begin(self.r, owner_authorized=True))
            self.assertEqual(self.r.conversation_turn.state, State.IDLE)
        finally:
            self.release.set(); t.join(3)
        self.assertEqual(result, [{'ok': True}])
        self.assertTrue(begin(self.r, owner_authorized=True))

    def test_voice_cancel_releases_only_own_reservation(self):
        self.assertTrue(self.r._chat_gate.enter('a'*32))
        self.assertTrue(cancel(self.r, owner_authorized=True))
        self.assertFalse(self.r._chat_gate.enter())
        self.assertTrue(self.r._chat_gate.cancel('a'*32))
        self.r._chat_gate.leave()
        self.f.speaking()
        self.assertTrue(cancel(self.r, owner_authorized=True))
        self.assertTrue(self.chat('hello')['ok'])

    def test_stale_completion_does_not_release_current_voice(self):
        old = self.f.speaking(); invalidate(self.r); new = self.f.speaking()
        self.assertFalse(self.f.finish(old))
        self.assertEqual(self.chat('hello')['error'], 'chat_busy')
        self.assertTrue(self.f.finish(new))
        self.assertTrue(self.chat('hello')['ok'])

    def test_local_controls_remain_available(self):
        old = self.f.speaking()
        self.assertTrue(self.chat('/memory clear CONFIRM')['ok'])
        self.assertFalse(self.f.finish(old))
        self.assertTrue(self.chat('hello')['ok'])

    def test_storage_failure_releases_voice_reservation(self):
        self.f.memory.record.side_effect = OSError('disk')
        self.assertFalse(self.f.finish(self.f.speaking()))
        self.assertTrue(self.chat('hello')['ok'])

    def test_direct_idle_transition_releases(self):
        g = self.f.speaking()
        self.assertTrue(advance(self.r,g,State.IDLE,owner_authorized=True))
        self.assertTrue(self.chat('hello')['ok'])

    def test_provider_error_releases_text_reservation(self):
        with self.assertRaises(RuntimeError): self.chat('raise')
        self.assertTrue(begin(self.r, owner_authorized=True))

    def test_voice_reservation_cannot_be_cancelled_by_text_id(self):
        self.f.speaking()
        self.assertFalse(self.r._chat_gate.cancel('a'*32))
        self.assertEqual(self.chat('hello')['error'], 'chat_busy')

    def test_sync_rejection_releases_failed_begin(self):
        self.r.conversation_activity.sync = lambda **kw: False
        self.assertFalse(begin(self.r, owner_authorized=True))
        self.assertEqual(self.r.conversation_turn.state, State.IDLE)
        self.assertTrue(self.chat('hello')['ok'])


if __name__ == '__main__': unittest.main()
