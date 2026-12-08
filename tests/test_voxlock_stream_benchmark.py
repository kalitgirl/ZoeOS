import unittest
from unittest.mock import Mock, patch
import numpy as np
from modules.ZoeVoiceGen import voxlock_stream_benchmark as b
from modules.ZoeVoiceGen.voxlock_streaming import StreamingIsolation
import threading

class Stream:
    def __init__(self, gain=.5): self.tail=np.zeros(0,np.float32);self.gain=gain
    def push(self,audio,frames_per_run):
        x=np.concatenate([self.tail,audio]);cut=max(0,len(x)-384);self.tail=x[cut:];return x[:cut]*self.gain
    def flush(self): return self.tail*self.gain

class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.s=StreamingIsolation.__new__(StreamingIsolation)
        self.s._lock=threading.Lock();self.s._generation=0;self.s._reset()
        self.s._engine=Mock();self.s._engine.isolate.side_effect=lambda audio,sample:audio*.5
        self.s._engine.stream.side_effect=lambda sample:Stream()
        self.audio=np.linspace(-.8,.8,b.RATE,dtype=np.float32);self.sample=np.full(5*b.RATE,.2,np.float32)
    def report(self): return b.compare(self.s,self.audio,self.sample)
    def test_three_schedules_exact_parity(self):
        r=self.report();self.assertEqual(r['state'],'parity_met_for_review');self.assertEqual(len(r['runs']),3)
        self.assertTrue(all(x['peak_error']==0 and x['max_join_jump_error']==0 and x['samples']==b.RATE for x in r['runs']))
        self.assertTrue(all(x['output_sha256']==r['batch_sha256'] for x in r['runs']))
    def test_fresh_state_and_single_batch(self):
        self.report();self.s._engine.isolate.assert_called_once();self.assertEqual(self.s._engine.stream.call_count,3);self.assertIsNone(self.s._stream)
    def test_difference_detected(self):
        self.s._engine.stream.side_effect=lambda sample:Stream(.4)
        r=self.report();self.assertEqual(r['state'],'parity_not_met');self.assertTrue(all(not x['parity_met'] for x in r['runs']))
    def test_pending_and_first_output_accounting(self):
        r=self.report();self.assertTrue(all(x['max_pending_samples']==384 for x in r['runs']));self.assertEqual(r['runs'][0]['first_output_input_samples'],480)
    def test_timing_fields(self):
        r=self.report();self.assertTrue(all(x['real_time_factor']>=0 and x['max_push_seconds']>=x['p95_push_seconds']>=0 for x in r['runs']))
    def test_silent_parity_not_quality(self):
        self.s._engine.isolate.side_effect=lambda audio,sample:audio*0;self.s._engine.stream.side_effect=lambda sample:Stream(0)
        r=self.report();self.assertTrue(r['batch_silent']);self.assertFalse(r['quality_measured']);self.assertFalse(r['production_ready'])
    def test_busy_does_not_cancel_existing(self):
        g=self.s.begin(self.sample)
        with self.assertRaisesRegex(RuntimeError,'busy'):self.report()
        self.assertTrue(self.s.cancel(g))
    def test_failed_stream_cleans_up(self):
        stream=Mock();stream.push.side_effect=RuntimeError('broken');self.s._engine.stream.side_effect=None;self.s._engine.stream.return_value=stream
        with self.assertRaises(RuntimeError):self.report()
        self.assertIsNone(self.s._stream)
    def test_silent_input_no_engine(self):
        self.audio[:]=0
        with self.assertRaises(ValueError):self.report()
        self.s._engine.isolate.assert_not_called()
    def test_batch_alignment_rejected(self):
        self.s._engine.isolate.side_effect=None;self.s._engine.isolate.return_value=np.zeros(3,np.float32)
        with self.assertRaises(ValueError):self.report()
        self.s._engine.stream.assert_not_called()

if __name__=='__main__':unittest.main()
