import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from subprocess import CompletedProcess, TimeoutExpired
from zoeos_integration.local_llama_transport import LocalLlamaTransport


class LocalLlamaTests(unittest.TestCase):
    def test_missing_model_never_launches(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch("subprocess.run") as run:
                reply = LocalLlamaTransport(Path(folder)/"cli", Path(folder)/"m.gguf").generate([], instructions="Zoe")
                self.assertFalse(reply.ok)
                run.assert_not_called()

    def test_local_reply_and_no_shell(self):
        with tempfile.TemporaryDirectory() as folder:
            exe, model = Path(folder)/"cli", Path(folder)/"m.gguf"
            exe.touch()
            exe.chmod(0o700)
            model.write_bytes(b'GGUF fixture')
            with patch("subprocess.run", return_value=CompletedProcess([], 0, "Hello", "")) as run:
                reply = LocalLlamaTransport(exe, model).generate([{"role":"user","content":"Hi"}], instructions="Zoe")
                self.assertTrue(reply.ok)
                self.assertEqual(reply.text, "Hello")
                self.assertFalse(run.call_args.kwargs["shell"])

    def test_timeout_has_no_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            exe, model = Path(folder)/"cli", Path(folder)/"m.gguf"
            exe.touch()
            exe.chmod(0o700)
            model.write_bytes(b'GGUF fixture')
            with patch("subprocess.run", side_effect=TimeoutExpired("cli", 1)) as run:
                self.assertFalse(LocalLlamaTransport(exe, model).generate([], instructions="Zoe").ok)
                run.assert_called_once()

    def test_empty_model_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            exe, model = Path(folder)/"cli", Path(folder)/"m.gguf"
            exe.touch()
            exe.chmod(0o700)
            model.touch()
            with patch("subprocess.run") as run:
                self.assertFalse(LocalLlamaTransport(exe, model).generate([], instructions="Zoe").ok)
                run.assert_not_called()
