import csv
from pathlib import Path
import tempfile
import unittest
import wave
from zoeos_integration import zoespeech_wake_train as train


class WakeTrainingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.rows=[]
        for i,(label,split) in enumerate((("positive","train"),("negative","train"),
                                          ("positive","test"),("negative","test"))):
            name=f"{i}.wav"
            with wave.open(str(self.root/name),"wb") as output:
                output.setnchannels(1);output.setsampwidth(2);output.setframerate(16000)
                output.writeframes(bytes([i,0])*16000)
            self.rows.append(dict(path=name,label=label,split=split,group=f"group{i}",consent="yes"))

    def write(self):
        path=self.root/"manifest.csv"
        with path.open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=["path","label","split","group","consent"])
            w.writeheader();w.writerows(self.rows)
        return path

    def test_valid_manifest(self):
        self.assertEqual(len(train.manifest(self.write())),4)

    def test_source_leakage(self):
        self.rows[2]["group"]=self.rows[0]["group"]
        with self.assertRaisesRegex(ValueError,"source_group_leakage"):
            train.manifest(self.write())

    def test_unconsented_sample(self):
        self.rows[0]["consent"]="no"
        with self.assertRaisesRegex(ValueError,"invalid_or_unconsented_row"):
            train.manifest(self.write())

    def test_duplicate_audio(self):
        self.rows[2]["path"]=self.rows[0]["path"]
        with self.assertRaisesRegex(ValueError,"duplicate_audio"):
            train.manifest(self.write())

    def test_missing_test_class(self):
        self.rows.pop()
        with self.assertRaisesRegex(ValueError,"missing_split_class"):
            train.manifest(self.write())


if __name__=="__main__":
    unittest.main()
