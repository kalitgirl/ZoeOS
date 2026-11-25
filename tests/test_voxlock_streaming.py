import hashlib
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import numpy as np
from modules.ZoeVoiceGen import voxlock_streaming as s
from modules.ZoeVoiceGen.voxlock_candidate import FILES, VERSION


class FakeStream:
    def __init__(self): self.pending = np.zeros(0, np.float32)
    def push(self, audio, frames_per_run):
        assert frames_per_run == 16
        data = np.concatenate((self.pending, audio))
        cut = max(0, len(data)-384)
        self.pending = data[cut:]
        return data[:cut] * .5
    def flush(self): return self.pending * .5


class StreamingTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.root = Path(t.name); self.hashes = []
        for name in FILES:
            raw = name.encode(); (self.root/name).write_bytes(raw)
            self.hashes.append(hashlib.sha256(raw).hexdigest())
        self.engine = Mock(); self.engine.enroll.get_providers.return_value = ['CPUExecutionProvider']
        self.engine.chunk.get_providers.return_value = ['CPUExecutionProvider']
        self.engine.stream.side_effect = lambda sample: FakeStream()
        self.factory = Mock(return_value=self.engine)
        self.fake = SimpleNamespace(__version__=VERSION, VoxLock=self.factory)
        self.addCleanup(patch.stopall); patch.dict('sys.modules', {'voxlock':self.fake}).start()
        self.sample = np.full(5*s.RATE,.2,np.float32)
        self.audio = np.linspace(-.8,.8,s.RATE,dtype=np.float32)
    def session(self): return s.StreamingIsolation(self.root,self.hashes)
    def test_chunk_continuity_and_exact_flush(self):
        x=self.session(); g=x.begin(self.sample); chunks=[]
        for i,a in enumerate(np.array_split(self.audio,17)): chunks.append(x.push(g,i,a))
        chunks.append(x.finish(g,17)); np.testing.assert_array_equal(np.concatenate(chunks), self.audio*.5)
        self.engine.stream.assert_called_once();self.factory.assert_called_once_with(model_dir=str(self.root),precision='int8',threads=1)
    def test_model_resident_new_stream_each_turn(self):
        x=self.session();g=x.begin(self.sample);x.push(g,0,self.audio);x.finish(g,1)
        h=x.begin(self.sample);self.assertNotEqual(g,h);x.push(h,0,self.audio);x.finish(h,1)
        self.assertEqual(self.engine.stream.call_count,2);self.assertEqual(self.factory.call_count,1)
    def test_stale_cancel_and_push_do_not_affect_new(self):
        x=self.session();g=x.begin(self.sample);x.cancel(g);h=x.begin(self.sample)
        self.assertFalse(x.cancel(g))
        with self.assertRaises(ValueError):x.push(g,0,self.audio)
        x.push(h,0,self.audio);x.finish(h,1)
    def test_duplicate_and_gap_rejected_without_advancing(self):
        x=self.session();g=x.begin(self.sample)
        with self.assertRaises(ValueError):x.push(g,1,self.audio)
        x.push(g,0,self.audio)
        for n in (0,2,True):
            with self.assertRaises(ValueError):x.push(g,n,self.audio)
        x.finish(g,1)
    def test_busy_and_explicit_non_silent_enrollment(self):
        x=self.session()
        with self.assertRaises(ValueError):x.begin(np.zeros_like(self.sample))
        g=x.begin(self.sample)
        with self.assertRaises(RuntimeError):x.begin(self.sample)
        self.assertTrue(x.cancel(g));self.assertFalse(x.cancel(g))
    def test_invalid_current_chunk_discards_state(self):
        x=self.session();g=x.begin(self.sample)
        with self.assertRaises(ValueError):x.push(g,0,np.array([np.nan]))
        self.assertFalse(x.cancel(g));self.assertGreater(x.begin(self.sample),g)
    def test_buffer_and_overproduction_rejected(self):
        for output in (np.zeros(0,np.float32),np.zeros(s.RATE+1,np.float32)):
            stream=Mock();stream.push.return_value=output;self.engine.stream.side_effect=None;self.engine.stream.return_value=stream
            x=self.session();g=x.begin(self.sample)
            with self.assertRaises(ValueError):x.push(g,0,self.audio)
            self.assertFalse(x.cancel(g))
    def test_short_or_misaligned_final_output_rejected(self):
        x=self.session();g=x.begin(self.sample);x.push(g,0,self.audio[:100])
        with self.assertRaises(ValueError):x.finish(g,1)
        g=x.begin(self.sample);x.push(g,0,self.audio);x._stream.pending=np.zeros(2,np.float32)
        with self.assertRaises(ValueError):x.finish(g,1)
        self.assertFalse(x.cancel(g))
    def test_total_duration_bound(self):
        x=self.session();g=x.begin(self.sample)
        with patch.object(s,'MAX_TOTAL',s.RATE):
            x.push(g,0,self.audio)
            with self.assertRaises(ValueError):x.push(g,1,self.audio[:1])
        self.assertFalse(x.cancel(g))
    def test_model_integrity_and_cpu_provider(self):
        self.engine.chunk.get_providers.return_value=['CUDAExecutionProvider']
        with self.assertRaisesRegex(ValueError,'cpu_only'):self.session()
        self.factory.reset_mock();(self.root/FILES[0]).write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError,'digest'):self.session()
        self.factory.assert_not_called()


if __name__=='__main__': unittest.main()
