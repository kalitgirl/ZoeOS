import unittest
from zoeos_integration.zoespeech_transcript import Transcript


class TranscriptTests(unittest.TestCase):
    def test_overlap(self):
        t = Transcript()
        t.append("Hello there Zoe", sequence=0)
        self.assertEqual(t.append("there Zoe, how are you", sequence=1, overlap=True)["text"],
                         "Hello there Zoe how are you")

    def test_repetition(self):
        t = Transcript()
        t.append("no no", sequence=0)
        self.assertEqual(t.append("no no", sequence=1, overlap=True)["text"], "no no no no")

    def test_nonoverlap(self):
        t = Transcript()
        t.append("very good", sequence=0)
        self.assertEqual(t.append("very good", sequence=1)["text"], "very good very good")

    def test_sequence_and_final(self):
        t = Transcript()
        with self.assertRaises(ValueError):
            t.append("late", sequence=1)
        self.assertFalse(t.append("hello", sequence=0)["final"])
        self.assertTrue(t.finish()["final"])
        with self.assertRaises(ValueError):
            t.append("late", sequence=1)
