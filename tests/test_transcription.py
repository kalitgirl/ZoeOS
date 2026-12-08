"""Offline tests: no API calls, credentials, or microphone hardware."""
import io
import json
import os
import unittest
import wave
from unittest.mock import patch
from urllib.error import HTTPError

from zoeos_integration import transcription as t


class Response(io.BytesIO):
    pass


class FakeOpener:
    def __init__(self, payload=b'{"text":"Hello Zoe"}', error=None):
        self.payload = payload
        self.error = error
        self.request = None

    def open(self, request, timeout):
        self.request = request
        if self.error:
            raise self.error
        return Response(self.payload)


class TranscriptionTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"OPENAI_API_KEY": "test-only",
                                     "ZOEOS_CLOUD_TRANSCRIPTION": "1",
                                     "ZOEOS_TRANSCRIPTION_PROVIDER": "cloud",
                                     "ZOEOS_ALLOW_PAID_SPEECH": "1",
                                     "ZOEOS_TRANSCRIPTION_MODEL": "gpt-transcribe"}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_default_local_even_with_cloud_credentials(self):
        os.environ.pop("ZOEOS_TRANSCRIPTION_PROVIDER")
        with patch.object(t.zoespeech_local, "configuration", return_value={"configured": False, "provider": "zoespeech_local"}):
            self.assertEqual(t.configuration()["provider"], "zoespeech_local")

    def test_paid_permission_required(self):
        os.environ.pop("ZOEOS_ALLOW_PAID_SPEECH")
        provider = FakeOpener()
        self.assertFalse(t.configuration()["configured"])
        with self.assertRaises(t.TranscriptionError):
            t.transcribe(b"audio", "audio/wav", opener=provider)
        self.assertIsNone(provider.request)

    def test_default_off(self):
        os.environ.pop("ZOEOS_CLOUD_TRANSCRIPTION")
        self.assertFalse(t.configuration()["configured"])
        with self.assertRaises(t.TranscriptionError):
            t.transcribe(b"audio", "audio/wav", opener=FakeOpener())

    def test_missing_key_and_unknown_model(self):
        os.environ.pop("OPENAI_API_KEY")
        self.assertFalse(t.configuration()["configured"])
        os.environ["OPENAI_API_KEY"] = "test-only"
        os.environ["ZOEOS_TRANSCRIPTION_MODEL"] = "unknown"
        self.assertFalse(t.configuration()["configured"])

    def test_request_and_legacy_model(self):
        for model in ("gpt-transcribe", "whisper-1"):
            os.environ["ZOEOS_TRANSCRIPTION_MODEL"] = model
            provider = FakeOpener()
            result = t.transcribe(b"example bytes", "audio/webm;codecs=opus", opener=provider)
            self.assertEqual(result["text"], "Hello Zoe")
            self.assertEqual(result["model"], model)
            self.assertEqual(provider.request.full_url, t.ENDPOINT)
            self.assertEqual(provider.request.get_header("Authorization"), "Bearer test-only")
            self.assertIn(model.encode(), provider.request.data)
            language = b"languages[]" if model == "gpt-transcribe" else b"language"
            self.assertIn(b'name="' + language + b'"\r\n\r\nen', provider.request.data)
            self.assertIn(b'filename="recording.webm"', provider.request.data)
            self.assertIn(b"example bytes", provider.request.data)

    def test_invalid_inputs(self):
        for audio, mime, status in [(b"", "audio/wav", 400), (b"x", "text/plain", 415)]:
            with self.assertRaises(t.TranscriptionError) as caught:
                t.transcribe(audio, mime, opener=FakeOpener())
            self.assertEqual(caught.exception.status, status)
        with patch.object(t, "MAX_AUDIO_BYTES", 2):
            with self.assertRaises(t.TranscriptionError) as caught:
                t.transcribe(b"xxx", "audio/wav", opener=FakeOpener())
            self.assertEqual(caught.exception.status, 413)

    def test_provider_error_does_not_disclose_body(self):
        error = HTTPError(t.ENDPOINT, 429, "secret text", {}, None)
        with self.assertRaises(t.TranscriptionError) as caught:
            t.transcribe(b"x", "audio/mp4", opener=FakeOpener(error=error))
        self.assertEqual(str(caught.exception), "provider_rate_limited")
        self.assertEqual(caught.exception.status, 429)

    def test_local_route_never_calls_cloud(self):
        os.environ["ZOEOS_TRANSCRIPTION_PROVIDER"] = "local"
        os.environ.pop("OPENAI_API_KEY")
        local = {"enabled": True, "configured": True, "provider": "zoespeech_local",
                 "model": "base.en", "language": "en", "checkpoint": "/private/weights"}
        result = {"ok": True, "text": "Hello Zoe", "provider": "zoespeech_local"}
        with patch.object(t.zoespeech_local, "configuration", return_value=local), \
             patch.object(t.zoespeech_local, "transcribe", return_value=result) as run:
            self.assertNotIn("checkpoint", t.configuration())
            self.assertEqual(t.transcribe(b"audio", "audio/wav", opener=FakeOpener()), result)
            run.assert_called_once_with(b"audio")

    def test_local_not_ready_never_falls_back_to_cloud(self):
        os.environ["ZOEOS_TRANSCRIPTION_PROVIDER"] = "local"
        with patch.object(t.zoespeech_local, "configuration",
                          return_value={"enabled": True, "configured": False, "provider": "zoespeech_local"}):
            with self.assertRaises(t.TranscriptionError):
                t.transcribe(b"audio", "audio/wav", opener=FakeOpener())

    def test_live_pcm_route_is_local_only(self):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            wav.writeframes(b"\x00\x00" * 16000)
        audio = buf.getvalue()
        with self.assertRaises(t.TranscriptionError):
            t.transcribe_local_window(audio)
        os.environ["ZOEOS_TRANSCRIPTION_PROVIDER"] = "local"
        config = {"enabled": True, "configured": True, "provider": "zoespeech_local"}
        with patch.object(t.zoespeech_local, "configuration", return_value=config), \
             patch.object(t.zoespeech_local, "transcribe", return_value={"ok": True}) as run:
            self.assertEqual(t.transcribe_local_window(audio), {"ok": True})
            run.assert_called_once_with(audio)
            with self.assertRaises(t.TranscriptionError):
                t.transcribe_local_window(b"bad audio")
            run.assert_called_once()

    def test_bad_response(self):
        for payload in (b'not json', b'{"text":123}', b'[]'):
            with self.assertRaises(t.TranscriptionError):
                t.transcribe(b"x", "audio/wav", opener=FakeOpener(payload))


if __name__ == "__main__":
    unittest.main()
