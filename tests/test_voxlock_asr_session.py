import unittest
from unittest.mock import Mock
from modules.ZoeVoiceGen.voxlock_asr_session import Session


class SessionTests(unittest.TestCase):
    def make(self):
        self.decode = Mock(return_value={'text': 'hello Zoe'})
        self.loader = Mock(return_value=self.decode)
        self.reader = Mock(return_value=[0] * 16000)
        return Session('fixture', self.loader, self.reader, str.split, lambda: 4096)

    def test_load_once_and_repeat(self):
        with self.make() as session:
            a = session.transcribe('one.wav')
            b = session.transcribe('two.wav')
        self.loader.assert_called_once()
        self.assertEqual(self.decode.call_count, 2)
        self.assertEqual([a['index'], b['index']], [1, 2])
        self.assertEqual(a['recognized_words'], 2)
        self.assertEqual(a['audio_seconds'], 1)
        self.assertNotIn('hello', str(a))
        with self.assertRaisesRegex(RuntimeError, 'session_closed'):
            session.transcribe('three.wav')

    def test_decode_failure_closes(self):
        with self.make() as session:
            self.decode.side_effect = RuntimeError('decoder failure')
            with self.assertRaises(RuntimeError):
                session.transcribe('one.wav')
            with self.assertRaisesRegex(RuntimeError, 'session_closed'):
                session.transcribe('two.wav')
        self.decode.assert_called_once()

    def test_invalid_result_closes(self):
        with self.make() as session:
            self.decode.return_value = None
            with self.assertRaises(ValueError):
                session.transcribe('one.wav')
            with self.assertRaisesRegex(RuntimeError, 'session_closed'):
                session.transcribe('two.wav')

    def test_bad_input_does_not_consume_session(self):
        with self.make() as session:
            self.reader.side_effect = [ValueError('bad wav'), [0] * 16000]
            with self.assertRaises(ValueError):
                session.transcribe('bad.wav')
            self.assertEqual(session.transcribe('good.wav')['index'], 1)
        self.decode.assert_called_once()

    def test_limit(self):
        with self.make() as session:
            for _ in range(64):
                session.transcribe('audio.wav')
            with self.assertRaisesRegex(RuntimeError, 'session_limit'):
                session.transcribe('audio.wav')
        self.assertEqual(self.decode.call_count, 64)

    def test_close_idempotent(self):
        session = self.make()
        session.close()
        session.close()
        with self.assertRaisesRegex(RuntimeError, 'session_closed'):
            session.transcribe('audio.wav')
        self.decode.assert_not_called()
