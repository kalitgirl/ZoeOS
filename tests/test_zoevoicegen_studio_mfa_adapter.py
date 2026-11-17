"""MFA adapter tests use a mock executable; they do not validate real MFA alignment."""
import hashlib
import os
import stat
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from modules.ZoeVoiceGen.studio.mfa_adapter import parse_mfa_textgrid, run_mfa_alignment


def textgrid(phone='AH0'):
    return f'''File type = "ooTextFile"
Object class = "TextGrid"
xmin = 0
xmax = 1
tiers? <exists>
size = 2
item []:
    item [1]:
        class = "IntervalTier"
        name = "words"
        xmin = 0
        xmax = 1
        intervals: size = 1
        intervals [1]:
            xmin = 0
            xmax = 1
            text = "HELLO"
    item [2]:
        class = "IntervalTier"
        name = "phones"
        xmin = 0
        xmax = 1
        intervals: size = 3
        intervals [1]:
            xmin = 0
            xmax = 0.1
            text = "sil"
        intervals [2]:
            xmin = 0.1
            xmax = 0.7
            text = "{phone}"
        intervals [3]:
            xmin = 0.7
            xmax = 1
            text = "spn"
'''


class MFAAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.wav = self.root / 'final.wav'
        with wave.open(str(self.wav), 'wb') as out:
            out.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
            out.writeframes(struct.pack('<h', 0) * 16000)
        self.dictionary = self.root / 'dictionary.dict'
        self.dictionary.write_text('HELLO HH AH0 L OW1\n')
        self.model = self.root / 'model.zip'
        self.model.write_bytes(b'fixture')
        self.engine = self.root / 'fake-mfa'
        self.engine.write_text('''#!/usr/bin/env python3
import pathlib,sys
if sys.argv[1] == '--version':
    print('MFA version 3.3.0')
    sys.exit(0)
if sys.argv[1] == 'align':
    output = pathlib.Path(sys.argv[5]); output.mkdir(parents=True,exist_ok=True)
    (output / 'utterance.TextGrid').write_text(''' + repr(textgrid()) + ''')
    sys.exit(0)
sys.exit(1)
''')
        self.engine.chmod(self.engine.stat().st_mode | stat.S_IXUSR)

    def tearDown(self):
        self.temp.cleanup()

    def align(self, **kwargs):
        return run_mfa_alignment(self.wav, 'Hello', dictionary=self.dictionary,
                                 acoustic_model=self.model, executable=str(self.engine), **kwargs)

    def test_parse_phones_only_and_skip_unknown(self):
        segments = parse_mfa_textgrid(textgrid())
        self.assertEqual([x['phoneme'] for x in segments], ['SIL', 'AH0'])
        self.assertTrue(all(x['confidence'] is None for x in segments))

    def test_mock_executable_end_to_end_contract(self):
        result = self.align()
        self.assertEqual(result['engine'], {'name': 'Montreal Forced Aligner', 'version': '3.3.0'})
        self.assertEqual(result['audio_sha256'], hashlib.sha256(self.wav.read_bytes()).hexdigest())
        self.assertFalse(result['accuracy_human_reviewed'])
        self.assertEqual(result['segments'][1]['confidence'], None)
        self.assertEqual(result['segments'][1]['end_seconds'], .7)

    def test_missing_binary_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, 'mfa_engine_not_installed'):
            run_mfa_alignment(self.wav, 'Hello', dictionary=self.dictionary,
                              acoustic_model=self.model, executable='/nonexistent/mfa')

    def test_missing_models_fails_closed(self):
        self.model.unlink()
        with self.assertRaisesRegex(RuntimeError, 'mfa_models_not_configured'):
            self.align()

    def test_invalid_phoneme_inventory_fails_closed(self):
        with self.assertRaisesRegex(ValueError, 'unsupported_mfa_phoneme_inventory'):
            parse_mfa_textgrid(textgrid('ɐ'))

    def test_silence_only_cannot_claim_speech_alignment(self):
        with self.assertRaisesRegex(ValueError, 'mfa_no_speech_phonemes'):
            parse_mfa_textgrid(textgrid('sil'))

    def test_no_phone_tier_fails_closed(self):
        with self.assertRaisesRegex(ValueError, 'mfa_phone_tier_missing_or_empty'):
            parse_mfa_textgrid(textgrid().replace('name = "phones"', 'name = "other"'))

    def test_bad_times_fail_closed(self):
        with self.assertRaisesRegex(ValueError, 'invalid_mfa_phone_interval'):
            parse_mfa_textgrid(textgrid().replace('xmax = 0.7', 'xmax = nan'))

    def test_duplicate_phone_tier_fails_closed(self):
        with self.assertRaisesRegex(ValueError, 'duplicate_mfa_phone_tier'):
            parse_mfa_textgrid(textgrid() + textgrid().split('    item [2]:', 1)[1].replace('class = "IntervalTier"', 'item [3]:\n        class = "IntervalTier"', 1))

    def test_reject_multiline_transcript_and_timeout(self):
        with self.assertRaisesRegex(ValueError, 'invalid_mfa_transcript'):
            run_mfa_alignment(self.wav, 'Hello\nthere', dictionary=self.dictionary,
                              acoustic_model=self.model, executable=str(self.engine))
        with self.assertRaisesRegex(ValueError, 'invalid_mfa_timeout'):
            self.align(timeout_seconds=0)

    def test_modified_staged_wav_is_rejected(self):
        script = self.engine.read_text()
        script = script.replace(
            '    output = pathlib.Path(sys.argv[5]);',
            '    (pathlib.Path(sys.argv[2]) / "utterance.wav").write_bytes(b"tampered")\\n'
            '    output = pathlib.Path(sys.argv[5]);'
        )
        self.engine.write_text(script)
        with self.assertRaisesRegex(ValueError, 'mfa_staged_audio_changed'):
            self.align()

    def test_modified_final_wav_fails_closed(self):
        self.wav.write_bytes(b'not a wav')
        with self.assertRaises((ValueError, wave.Error, EOFError)):
            self.align()


if __name__ == '__main__':
    unittest.main()
