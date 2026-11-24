"""Explicitly provisioned local llama.cpp transport; no automatic fallback."""
import subprocess
import os
from collections import deque
from pathlib import Path
from .cognitive_transport import CognitiveTransport, CognitiveReply
from .free_runtime_policy import ProviderKind, admit_provider


class LocalLlamaTransport(CognitiveTransport):
    name = "local_llama"

    def __init__(self, executable, model, *, timeout=120):
        self.executable = Path(executable).expanduser().resolve()
        self.model = Path(model).expanduser().resolve()
        self.timeout = timeout

    @property
    def configured(self):
        try:
            return (self.executable.is_file() and os.access(self.executable, os.X_OK)
                    and self.model.is_file() and self.model.stat().st_size > 0
                    and self.model.suffix.lower() == ".gguf")
        except OSError:
            return False

    def health(self):
        return {"ok": False, "provider": self.name, "configured": self.configured,
                "inference_verified": False, "reason": "inference_probe_required"}

    def generate(self, messages, *, instructions):
        if not admit_provider(ProviderKind.LOCAL, available=self.configured).allowed:
            return CognitiveReply(ok=False, provider=self.name, error="local_model_unavailable")
        # Host-provisioned executable only. No shell, download or cloud fallback.
        # Text-only prototype; reject unsupported attachment inputs.
        parts = [str(instructions)]
        for item in deque(messages, maxlen=24):
            role = item.get("role", "user")
            if role not in ("user", "assistant", "zoe"):
                continue
            content = item.get("content", "")
            if not isinstance(content, str):
                return CognitiveReply(ok=False, provider=self.name, error="unsupported_local_input")
            parts.append(("Assistant" if role in ("assistant", "zoe") else "User") + ": " + content)
        prompt = "\n".join(parts + ["Assistant:"])
        if len(prompt) > 24000:
            return CognitiveReply(ok=False, provider=self.name, error="local_context_too_large")
        try:
            result = subprocess.run(
                [str(self.executable), "-m", str(self.model), "-p", prompt,
                 "-n", "256", "--no-display-prompt", "--simple-io", "--no-conversation"],
                stdin=subprocess.DEVNULL, capture_output=True, text=True,
                timeout=self.timeout, check=False, shell=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return CognitiveReply(ok=False, provider=self.name, error="local_execution_failed")
        if result.returncode or not result.stdout.strip():
            return CognitiveReply(ok=False, provider=self.name, error="local_inference_failed")
        return CognitiveReply(ok=True, provider=self.name, model=self.model.name, text=result.stdout.strip())
