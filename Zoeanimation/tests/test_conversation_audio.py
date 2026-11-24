import struct
import unittest
from Zoeanimation.adapters.ltx2.conversation_audio import ConversationAudio

QUIET = bytes(640)
SPEECH = struct.pack("<320h", *([5000] * 320))

class ConversationAudioTests(unittest.TestCase):
    def setUp(self):
        try:
            self.pipe = ConversationAudio()
        except ImportError:
            self.skipTest("Optional NumPy is unavailable")

    def test_no_reference_is_passthrough(self):
        out = self.pipe.process(SPEECH)
        self.assertEqual(out.pcm,SPEECH)
        self.assertFalse(out.echo_filter_adapted)
        self.assertIsNone(out.interruption_session)

    def test_unverified_activity_cannot_interrupt(self):
        self.pipe.start_speaking(7)
        for _ in range(25):
            out=self.pipe.process(SPEECH,playback_reference=SPEECH,
                                  alignment_verified=True,correlation=1)
        self.assertIsNone(out.interruption_session)

    def test_verified_user_can_interrupt_once(self):
        self.pipe.start_speaking(7)
        events=[]
        for _ in range(12):
            out=self.pipe.process(SPEECH,playback_reference=SPEECH,
                alignment_verified=True,correlation=.9,
                user_activity_confirmed=True,echo_clean_confirmed=True)
            events.append(out.interruption_session)
            self.assertEqual(out.echo_attenuation,1.)
            self.assertFalse(out.echo_filter_adapted)
        self.assertEqual(events.count(7),1)

    def test_rejects_unsupported_and_contradictory_metadata(self):
        with self.assertRaises(ValueError):
            self.pipe.process(SPEECH[:-2])
        with self.assertRaises(ValueError):
            self.pipe.process(QUIET,alignment_verified=True)
        with self.assertRaises(ValueError):
            self.pipe.process(QUIET,echo_clean_confirmed=True)
        with self.assertRaises(ValueError):
            self.pipe.process(QUIET,playback_reference=QUIET,correlation=float("nan"))

    def test_user_audio_bypasses_attenuation(self):
        out=self.pipe.process(SPEECH,playback_reference=QUIET,
            alignment_verified=True,correlation=1.,user_activity_confirmed=True)
        self.assertEqual(out.echo_attenuation,1.)
        self.assertEqual(out.pcm,SPEECH)

    def test_reset_clears_interruption_session(self):
        self.pipe.start_speaking(10)
        self.pipe.reset()
        out=self.pipe.process(QUIET)
        self.assertIsNone(out.interruption_session)

if __name__ == "__main__":
    unittest.main()
