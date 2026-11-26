import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock, Thread, Event
from types import SimpleNamespace
from unittest.mock import Mock
from zoeos_integration.conversation_memory import Memory, RECENT_TTL, safe
from zoeos_integration.working_memory import WorkingMemory
from zoeos_integration.voice_memory_context import build_voice_context


class VoiceMemoryContextTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.now=200*86400
        memory=Memory(Path(tmp.name)/'memory',clock=lambda:self.now)
        self.r=SimpleNamespace(memory=memory,memory_model_context=True,_attachment_context_used=False,
            _messages=[],_lock=RLock(),_working_memory=WorkingMemory(),_recall_memory=Mock(side_effect=memory.recall))

    def message(self, text, *, age=0, role='user', attachments=None):
        self.r._messages.append(SimpleNamespace(role=role,content=text,
            at=datetime.fromtimestamp(self.now-age,timezone.utc).isoformat(),attachments=attachments or []))

    def view(self, query='rig'):
        return build_voice_context(self.r,query,owner_authorized=True)

    def test_content_and_role(self):
        self.message('Earlier topic'); self.message('Earlier reply',role='zoe')
        self.assertEqual(self.view()['history'],[{'role':'user','content':'Earlier topic'},{'role':'assistant','content':'Earlier reply'}])
        self.assertEqual(self.view()['recalled_memory'],{'facts':[],'turns':[]})

    def test_opt_in_and_owner(self):
        self.r.memory_model_context=False
        self.assertIsNone(self.view()); self.r.memory_model_context=True
        self.assertIsNone(build_voice_context(self.r,'rig'))
        self.r._recall_memory.assert_not_called()

    def test_no_memory_and_attachment_context(self):
        self.r._attachment_context_used=True; self.assertIsNone(self.view())
        self.r._attachment_context_used=False; self.r.memory=None
        self.assertIsNone(self.view()); self.r._recall_memory.assert_not_called()

    def test_expired_future_and_malformed_times(self):
        self.message('expired',age=RECENT_TTL); self.message('future',age=-1)
        self.message('invalid'); self.r._messages[-1].at='bad'
        self.message('recent',age=RECENT_TTL-1)
        self.assertEqual([m['content'] for m in self.view()['history']],['recent'])

    def test_attachment_receipt_fails_closed(self):
        self.message('private',attachments=[{'attachment_id':'a'}])
        self.assertIsNone(self.view()); self.r._recall_memory.assert_not_called()

    def test_focus_only_for_short_continuation(self):
        self.r._working_memory.command('start rig Validate rig',safe)
        self.assertEqual(self.view('Next')['working_context']['id'],'rig')
        self.r._recall_memory.assert_called_with('Validate rig')
        self.assertIsNone(self.view('voice')['working_context'])
        self.r._recall_memory.assert_called_with('voice')

    def test_history_bound_and_invalid_query(self):
        for i in range(20): self.message(str(i))
        self.assertEqual(len(self.view()['history']),12)
        self.assertEqual(self.view()['history'][0]['content'],'8')
        for q in (' ',None,'x'*4001): self.assertIsNone(self.view(q))

    def test_storage_error_releases_lock(self):
        self.r._recall_memory.side_effect=OSError('disk')
        self.assertIsNone(self.view())
        acquired=[]
        def check():
            ok=self.r._lock.acquire(blocking=False); acquired.append(ok)
            if ok: self.r._lock.release()
        t=Thread(target=check); t.start(); t.join(2)
        self.assertEqual(acquired,[True])

    def test_busy_nonblocking(self):
        ready=Event(); done=Event()
        def hold():
            with self.r._lock: ready.set(); done.wait(2)
        t=Thread(target=hold); t.start()
        try:
            self.assertTrue(ready.wait(1)); self.assertIsNone(self.view())
        finally: done.set(); t.join(2)


if __name__=='__main__': unittest.main()
