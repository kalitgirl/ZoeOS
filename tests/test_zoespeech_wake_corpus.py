import io
import os
from pathlib import Path
import tempfile
import unittest
import wave
from zoeos_integration.zoespeech_wake_collect import add,validate
from zoeos_integration.zoespeech_wake_evaluate import match


def wav(value=500,seconds=1):
    buf=io.BytesIO()
    with wave.open(buf,"wb") as out:
        out.setnchannels(1);out.setsampwidth(2);out.setframerate(16000)
        out.writeframes(int(value).to_bytes(2,"little",signed=True)*int(16000*seconds))
    return buf.getvalue()


class CollectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"private"

    def test_requires_consent(self):
        with self.assertRaisesRegex(ValueError,"consent"):
            add(self.root,wav(),"positive","train","speaker_a",False)
        self.assertFalse(self.root.exists())

    def test_private_storage_and_duplicate_rejection(self):
        name=add(self.root,wav(),"positive","train","speaker_a",True)
        self.assertEqual((self.root/name).stat().st_mode & 0o777,0o600)
        self.assertEqual(self.root.stat().st_mode & 0o777,0o700)
        with self.assertRaisesRegex(ValueError,"duplicate_audio"):
            add(self.root,wav(),"negative","test","speaker_b",True)

    def test_group_leakage(self):
        add(self.root,wav(),"positive","train","speaker_a",True)
        with self.assertRaisesRegex(ValueError,"source_group_leakage"):
            add(self.root,wav(600),"positive","test","speaker_a",True)

    def test_invalid_audio(self):
        for data in (wav(0),wav(seconds=3)):
            with self.assertRaises(ValueError):
                validate(data,"positive")

    def test_git_folder_rejected(self):
        (Path(self.tmp.name)/".git").mkdir()
        with self.assertRaisesRegex(ValueError,"outside_git"):
            add(self.root,wav(),"positive","train","speaker_a",True)

    def test_existing_public_folder_rejected(self):
        self.root.mkdir(mode=0o755)
        self.root.chmod(0o755)
        with self.assertRaisesRegex(ValueError,"private"):
            add(self.root,wav(),"positive","train","speaker_a",True)


class EvaluationTests(unittest.TestCase):
    def test_one_detection_per_event(self):
        result=match([1.2,1.3,3.0],[(.5,1.)],4.)
        self.assertEqual(result["tp"],1)
        self.assertEqual(result["fn"],0)
        self.assertEqual(result["false_activations"],2)

    def test_no_positive_events(self):
        result=match([.5,1.5],[],3.)
        self.assertEqual(result["positive_events"],0)
        self.assertEqual(result["false_activations"],2)

    def test_missed_event(self):
        self.assertEqual(match([],[(.1,.9)],2.)["fn"],1)


if __name__=="__main__":
    unittest.main()
