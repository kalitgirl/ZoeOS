import unittest
from threading import Event, Thread
from zoeos_integration.chat_lifecycle import ChatGate, single_chat, discarded_reply


class FakeRuntime:
    def __init__(self):
        self._chat_gate = ChatGate()
        self.started = Event()
        self.release = Event()
        self.calls = []
        self.revision = 0

    @single_chat
    def chat(self, text):
        self.calls.append(text)
        if text == '/memory clear CONFIRM':
            self.revision += 1
            return {'ok': True}
        if text == 'raise':
            raise RuntimeError('simulated provider failure')
        revision = self.revision
        if text == 'slow':
            self.started.set()
            if not self.release.wait(3):
                raise RuntimeError('test timeout')
        return discarded_reply() if revision != self.revision else {'ok': True, 'message': text}


class ChatLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.runtime = FakeRuntime()

    def start_request(self):
        results = []
        thread = Thread(target=lambda: results.append(self.runtime.chat('slow')),daemon=True)
        thread.start()
        self.addCleanup(thread.join,4)
        self.addCleanup(self.runtime.release.set)
        self.assertTrue(self.runtime.started.wait(2))
        return thread,results

    def test_parallel_request_rejected_without_execution(self):
        thread,results = self.start_request()
        for text in ('another request','/skill animation','/memoryhack'):
            self.assertEqual(self.runtime.chat(text)['error'],'chat_busy')
        self.assertEqual(self.runtime.calls,['slow'])
        self.runtime.release.set()
        thread.join(2)
        self.assertEqual(results,[{'ok':True,'message':'slow'}])
        self.assertTrue(self.runtime.chat('next')['ok'])

    def test_local_clear_can_invalidate_pending_reply(self):
        thread,results = self.start_request()
        self.assertTrue(self.runtime.chat('/memory clear CONFIRM')['ok'])
        self.assertEqual(self.runtime.chat('next')['error'],'chat_busy')
        self.runtime.release.set()
        thread.join(2)
        self.assertEqual(results,[discarded_reply()])
        self.assertTrue(self.runtime.chat('next')['ok'])

    def test_local_control_namespaces_only(self):
        thread,_ = self.start_request()
        for text in (' /memory list','/STYLE list','/personality show','/goal next'):
            self.assertTrue(self.runtime.chat(text)['ok'])
        for text in ('/stylehack','/goals','/skill evolution'):
            self.assertEqual(self.runtime.chat(text)['error'],'chat_busy')
        self.runtime.release.set()
        thread.join(2)

    def test_provider_error_releases_gate(self):
        with self.assertRaises(RuntimeError):
            self.runtime.chat('raise')
        self.assertTrue(self.runtime.chat('next')['ok'])

    def test_discarded_reply_is_text_only_and_warns_about_side_effects(self):
        result = discarded_reply()
        self.assertFalse(result['ok'])
        self.assertTrue(result['memory_command'])
        self.assertTrue(result['discarded_reply'])
        self.assertNotIn('avatar',result)
        self.assertNotIn('execution_receipt',result)
        self.assertIn('check its status before retrying',result['message'])


if __name__ == '__main__':
    unittest.main()
