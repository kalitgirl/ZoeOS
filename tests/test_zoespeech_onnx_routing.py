import os
import unittest
from unittest.mock import patch
from zoeos_integration import zoespeech_local as local


class OnnxRoutingTests(unittest.TestCase):
    def test_onnx_ready_without_pytorch_whisper(self):
        with patch.dict(os.environ, {"ZOEOS_LOCAL_SPEECH_BACKEND": "onnx", "ZOEOS_WHISPER_ONNX_DIR": "/models/whisper"}, clear=True), patch.object(local.zoespeech_onnx, "prerequisites", return_value=True), patch("shutil.which", return_value="/usr/bin/ffmpeg"), patch("importlib.util.find_spec", return_value=None), patch.object(local.zoespeech_speaker, "configuration", return_value={"enabled": False}):
            config = local.configuration()
            self.assertTrue(config["configured"])
            self.assertEqual(config["backend"], "onnx")

    def test_missing_onnx_model_fails_closed(self):
        with patch.dict(os.environ, {"ZOEOS_LOCAL_SPEECH_BACKEND": "onnx"}, clear=True), patch.object(local.zoespeech_onnx, "prerequisites", return_value=False), patch.object(local.zoespeech_speaker, "configuration", return_value={"enabled": False}):
            self.assertFalse(local.configuration()["configured"])

    def test_unknown_backend_rejected(self):
        with patch.dict(os.environ, {"ZOEOS_LOCAL_SPEECH_BACKEND": "unknown"}, clear=True), patch.object(local.zoespeech_speaker, "configuration", return_value={"enabled": False}):
            self.assertFalse(local.configuration()["configured"])
