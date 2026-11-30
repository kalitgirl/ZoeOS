import json
import unittest
from modules.ZoeVoiceGen.whisper_smoke_pair import CASES, MAX_REPORT, validate_report


class ReportTests(unittest.TestCase):
    def row(self, name='speech.wav'):
        digest, frames, silent = CASES[name]
        duration = frames / 16000
        return dict(state='asr_smoke_completed', model='fixture', audio_sha256=digest,
                    audio_seconds=duration, input_silent=silent, recognized_words=0 if silent else 8,
                    performance=dict(model_load_seconds=.4, decode_seconds=.2, wall_seconds=.8, peak_rss_bytes=1024),
                    wall_real_time_factor=.8/duration, decode_real_time_factor=.2/duration,
                    quality_measured=False, isolation_evaluated=False, production_ready=False,
                    runtime_readiness_changed=False)

    def reject(self, row):
        with self.assertRaises(ValueError):
            validate_report(json.dumps(row).encode(), 'fixture', 'speech.wav')

    def test_valid_speech_and_silence(self):
        for name in CASES:
            row = self.row(name)
            self.assertEqual(validate_report(json.dumps(row).encode(), 'fixture', name), row)

    def test_nonfinite(self):
        for value in (float('nan'), float('inf'), -float('inf'), 10**300):
            row = self.row(); row['performance']['decode_seconds'] = value
            self.reject(row)

    def test_extra_transcript_and_missing_metrics(self):
        row = self.row(); row['text'] = 'private transcript'; self.reject(row)
        row = self.row(); del row['performance']; self.reject(row)

    def test_duplicate_keys_and_size(self):
        raw = json.dumps(self.row()).encode()
        with self.assertRaises(ValueError):
            validate_report(b'{"model":"fixture",' + raw[1:], 'fixture', 'speech.wav')
        with self.assertRaises(ValueError):
            validate_report(b' ' * (MAX_REPORT+1), 'fixture', 'speech.wav')

    def test_invalid_words_and_flags(self):
        for key, value in [('recognized_words', True), ('recognized_words', 501), ('quality_measured', True), ('input_silent', 0)]:
            row = self.row(); row[key] = value; self.reject(row)

    def test_invalid_timings(self):
        row = self.row(); row['performance']['model_load_seconds'] = 3; self.reject(row)
        row = self.row(); row['decode_real_time_factor'] = 1; self.reject(row)
        row = self.row(); row['performance']['peak_rss_bytes'] = True; self.reject(row)

    def test_wrong_identity_and_digest(self):
        for key in ('model', 'audio_sha256'):
            row = self.row(); row[key] = 'wrong'; self.reject(row)

    def test_opt_in_reference_score(self):
        row = self.row(); row['reference_score'] = dict(reference_words=8, word_errors=2, word_error_rate=.25)
        self.assertEqual(validate_report(json.dumps(row).encode(), 'fixture', 'speech.wav', require_reference=True), row)
        self.reject(row)

    def test_invalid_reference_score(self):
        for score in (None, dict(reference_words=7, word_errors=2, word_error_rate=.25),
                      dict(reference_words=8, word_errors=9, word_error_rate=1.125),
                      dict(reference_words=8, word_errors=2, word_error_rate=.5)):
            row = self.row(); row['reference_score'] = score
            with self.assertRaises(ValueError):
                validate_report(json.dumps(row).encode(), 'fixture', 'speech.wav', require_reference=True)

    def test_reference_score_required_and_not_for_silence(self):
        for name in CASES:
            with self.assertRaises(ValueError):
                validate_report(json.dumps(self.row(name)).encode(), 'fixture', name, require_reference=True)
