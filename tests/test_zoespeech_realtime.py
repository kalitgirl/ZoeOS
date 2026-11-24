"""Offline protocol tests (no network or microphone)."""
import base64
import json
import unittest
from unittest.mock import Mock

from zoeos_integration import zoespeech_realtime as live


class LiveTests(unittest.TestCase):
    def setUp(self):
        self.socket = Mock()
        self.session = live.Session(self.socket)
        self.session.event({"type": "session.updated"})
        self.addCleanup(self.session.close)

    def test_session_contract(self):
        config = live.session_update()["session"]
        audio = config["audio"]["input"]
        self.assertEqual(config["type"], "transcription")
        self.assertEqual(audio["format"], {"type": "audio/pcm", "rate": 24000})
        self.assertEqual(audio["transcription"]["model"], "gpt-live-transcribe")
        self.assertEqual(audio["transcription"]["languages"], ["en"])
        self.assertIsNone(audio["turn_detection"])

    def test_append_and_sequence(self):
        audio = b"\x00\x01" * 2400
        status = self.session.append(audio, 0)
        self.assertEqual(status["next_sequence"], 1)
        sent = json.loads(self.socket.send.call_args.args[0])
        self.assertEqual(sent["type"], "input_audio_buffer.append")
        self.assertEqual(base64.b64decode(sent["audio"]), audio)
        with self.assertRaises(live.LiveError):
            self.session.append(audio, 0)

    def test_partial_and_matching_final(self):
        self.session.append(b"\x00\x00" * 2400, 0)
        self.session.event({"type": "conversation.item.input_audio_transcription.delta",
                            "item_id": "turn", "delta": "Hello"})
        self.assertEqual(self.session.status()["text"], "Hello")
        self.assertFalse(self.session.status()["final"])
        self.session.commit()
        self.session.event({"type": "conversation.item.input_audio_transcription.completed",
                            "item_id": "turn", "transcript": "Hello Zoe"})
        self.assertFalse(self.session.status()["final"])
        self.session.event({"type": "input_audio_buffer.committed", "item_id": "turn"})
        self.assertTrue(self.session.status()["final"])
        self.assertEqual(self.session.status()["text"], "Hello Zoe")

    def test_invalid_audio_and_closed_session(self):
        for audio in (b"", b"x", b"\x00" * (live.MAX_CHUNK + 2)):
            with self.assertRaises(live.LiveError):
                self.session.append(audio, 0)
        with self.assertRaises(live.LiveError):
            self.session.commit()
        self.session.close()
        with self.assertRaises(live.LiveError):
            self.session.append(b"\x00\x00", 0)

    def test_error_sanitization(self):
        self.session.event({"type": "error", "error": {"message": "private provider details"}})
        self.assertEqual(self.session.status()["error"], "live_provider_failed")
        self.assertFalse(self.session.status()["ok"])


if __name__ == "__main__":
    unittest.main()
