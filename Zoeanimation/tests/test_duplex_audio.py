import unittest
import struct
import random
from Zoeanimation.adapters.ltx2.echo_reference import EchoReference
from Zoeanimation.adapters.ltx2.duplex import DuplexGate
from Zoeanimation.adapters.ltx2.double_talk import DoubleTalkGate
from Zoeanimation.adapters.ltx2.residual_echo import suppress
from Zoeanimation.adapters.ltx2.speaker_gate import compare
from Zoeanimation.adapters.ltx2.target_extraction import extract

class DuplexAudioTests(unittest.TestCase):
    def test_reference_trim(self):
        ref=EchoReference(8000,1)
        ref.append(0,b"\x00\x00"*8000)
        ref.append(8000,b"\x01\x00"*100)
        self.assertIsNone(ref.read(0,1))
        self.assertEqual(ref.read(8000,100).pcm,b"\x01\x00"*100)

    def test_reference_discontinuity(self):
        ref=EchoReference()
        ref.append(0,b"\x00\x00")
        with self.assertRaises(ValueError):
            ref.append(2,b"\x00\x00")

    def test_interrupt_requires_evidence(self):
        gate=DuplexGate()
        gate.speaking(1)
        for _ in range(10):
            self.assertIsNone(gate.observe(.02,True,False,True).interrupt_session)
        for _ in range(7):
            self.assertIsNone(gate.observe(.02,True,True,True).interrupt_session)
        self.assertEqual(gate.observe(.02,True,True,True).interrupt_session,1)
        self.assertIsNone(gate.observe(.02,True,True,True).interrupt_session)

    def test_double_talk_freezes(self):
        gate=DoubleTalkGate()
        self.assertFalse(gate.observe(dt=.02,reference_rms=.1,microphone_rms=.1,
            correlation=.99,user_activity=True,alignment_verified=True).adapt)

    def test_residual_preserves_user(self):
        pcm=struct.pack("<320h",*([1000]*320))
        self.assertEqual(suppress(pcm,echo_correlation=1,reference_rms=.1,
            user_activity=True,alignment_verified=True).pcm,pcm)
        result=suppress(pcm,echo_correlation=1,reference_rms=.1,
            user_activity=False,alignment_verified=True)
        self.assertEqual(result.gain,.5)
        self.assertEqual(struct.unpack("<h",result.pcm[:2])[0],500)

    def test_speaker_abstention(self):
        self.assertEqual(compare(None,(1.,0.)).status,"unknown")
        self.assertEqual(compare((1.,0.),(1.,0.)).status,"candidate_match")
        self.assertEqual(compare((1.,0.),(0.,1.)).status,"candidate_nonmatch")

    def test_extraction_without_provider(self):
        result=extract(None,b"\x00\x00"*1600,(1.,),consent=True)
        self.assertIsNone(result.pcm)

    def test_synthetic_echo_delay(self):
        try:
            from Zoeanimation.adapters.ltx2.echo_delay import estimate
            import numpy
            import scipy
        except ImportError:
            self.skipTest("Optional DSP dependencies unavailable")
        rng=random.Random(42)
        values=[rng.randint(-10000,10000) for _ in range(640)]
        ref=struct.pack("<640h",*values)
        mic=struct.pack("<320h",*values[240:560])
        result=estimate(mic,ref,320)
        self.assertEqual(result.samples,80)
        self.assertTrue(result.confident)


    def test_interruption_confirmation_resets_after_unconfirmed_frame(self):
        gate = DuplexGate(confirmation_seconds=.16)
        gate.speaking(4)
        for _ in range(7):
            self.assertIsNone(gate.observe(.02, True, True, True).interrupt_session)
        self.assertIsNone(gate.observe(.02, True, False, True).interrupt_session)
        for _ in range(7):
            self.assertIsNone(gate.observe(.02, True, True, True).interrupt_session)
        self.assertEqual(gate.observe(.02, True, True, True).interrupt_session, 4)

    def test_interruption_requires_all_three_evidence_flags(self):
        gate = DuplexGate()
        gate.speaking(9)
        for _ in range(20):
            self.assertIsNone(gate.observe(.02, True, True, False).interrupt_session)
        self.assertIsNone(gate.observe(.02, False, True, True).interrupt_session)
        self.assertIsNone(gate.observe(.02, True, False, True).interrupt_session)

if __name__=="__main__":
    unittest.main()
