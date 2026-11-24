import unittest
import random
import struct
from Zoeanimation.adapters.ltx2.speaker_enrolment import SpeakerEnrolment
from Zoeanimation.adapters.ltx2.speaker_tracking import SpeakerTracker

class AudioLearningTests(unittest.TestCase):
    def test_enrolment_consent_and_clear(self):
        e=SpeakerEnrolment()
        vectors=[(1.,0.)]*3
        with self.assertRaises(ValueError):
            e.enrol(vectors,model_id="test")
        e.enrol(vectors,model_id="test",consent=True)
        self.assertEqual(e.evaluate((1.,0.),model_id="test").status,"candidate_match")
        self.assertEqual(e.evaluate((1.,0.),model_id="other").status,"unknown")
        e.clear()
        self.assertEqual(e.evaluate((1.,0.),model_id="test").status,"unknown")

    def test_tracking_and_overlap(self):
        t=SpeakerTracker("test")
        def observe(v,i,overlap=False):
            return t.observe(v,start=i,end=i+1,model_id="test",overlap=overlap)
        self.assertEqual(observe((1.,0.),0).speaker,"speaker-1")
        self.assertEqual(observe((0.,1.),1).speaker,"speaker-2")
        self.assertIsNone(observe((1.,0.),2,True).speaker)
        self.assertEqual(observe((1.,0.),3).speaker,"speaker-1")

    def test_echo_convergence_and_freeze(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("Optional NumPy unavailable")
        from Zoeanimation.adapters.ltx2.echo_filter import EchoFilter
        f=EchoFilter(taps=32,step=.25)
        rng=random.Random(42)
        history=[0,0,0]
        def frame():
            nonlocal history
            ref=[rng.randrange(-12000,12000,2) for _ in range(320)]
            source=history+ref
            mic=[int(source[i]*.5) for i in range(len(ref))]
            history=source[-3:]
            return struct.pack("<320h",*mic),struct.pack("<320h",*ref)
        for _ in range(40):
            mic,ref=frame()
            f.process(mic,ref,adapt=True)
        mic,ref=frame()
        result=f.process(mic,ref,adapt=False)
        self.assertLess(result.residual_rms,result.input_rms*.1)
        self.assertFalse(result.adapted)
        weights=f.weights.copy()
        mic,ref=frame()
        f.process(mic,ref,adapt=False)
        np.testing.assert_array_equal(weights,f.weights)


    def test_vad_chunk_boundaries_preserve_frame_alignment(self):
        from Zoeanimation.adapters.ltx2.voice_activity import VoiceActivity
        import struct
        frame = struct.pack("<320h", *([6000] * 320))
        vad = VoiceActivity()
        self.assertEqual(vad.feed(frame[:200]), ())
        first = vad.feed(frame[200:])
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0].start_sample, 0)
        self.assertEqual(first[0].pcm, frame)
        second = vad.feed(frame)
        self.assertEqual(len(second), 1)
        self.assertEqual(second[0].start_sample, 320)
        self.assertTrue(second[0].active)

    def test_vad_releases_after_sustained_quiet_and_resets(self):
        from Zoeanimation.adapters.ltx2.voice_activity import VoiceActivity
        import struct
        vad = VoiceActivity()
        loud = struct.pack("<320h", *([6000] * 320))
        quiet = bytes(640)
        vad.feed(loud)
        self.assertTrue(vad.feed(loud)[0].active)
        states = [vad.feed(quiet)[0].active for _ in range(10)]
        self.assertFalse(states[-1])
        vad.reset()
        self.assertEqual(vad.position, 0)
        self.assertFalse(vad.active)

    def test_double_talk_hold_prevents_immediate_readaptation(self):
        from Zoeanimation.adapters.ltx2.double_talk import DoubleTalkGate
        gate = DoubleTalkGate(hold_seconds=.25)
        frozen = gate.observe(dt=.02, reference_rms=.1, microphone_rms=.1,
            correlation=.99, user_activity=True, alignment_verified=True)
        self.assertFalse(frozen.adapt)
        for _ in range(12):
            decision = gate.observe(dt=.02, reference_rms=.1, microphone_rms=.1,
                correlation=.99, user_activity=False, alignment_verified=True)
            self.assertFalse(decision.adapt)
        decision = gate.observe(dt=.02, reference_rms=.1, microphone_rms=.1,
            correlation=.99, user_activity=False, alignment_verified=True)
        self.assertTrue(decision.adapt)


    def test_vad_adapts_noise_floor_without_false_activation(self):
        from Zoeanimation.adapters.ltx2.voice_activity import VoiceActivity
        vad = VoiceActivity()
        import struct
        noise = struct.pack("<320h", *([40, -40] * 160))
        speech = struct.pack("<320h", *([700] * 320))
        for _ in range(20):
            self.assertFalse(vad.feed(noise)[0].active)
        self.assertFalse(vad.feed(speech)[0].active)
        self.assertTrue(vad.feed(speech)[0].active)

    def test_vad_rejects_malformed_and_oversized_pcm(self):
        from Zoeanimation.adapters.ltx2.voice_activity import VoiceActivity
        vad = VoiceActivity()
        with self.assertRaises(ValueError):
            vad.feed(b"\\x00")
        with self.assertRaises(ValueError):
            vad.feed(bytes(32001 * 2))

if __name__=="__main__":
    unittest.main()
