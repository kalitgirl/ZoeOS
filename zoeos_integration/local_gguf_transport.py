"""Optional CPU-only GGUF transport; no downloader or network fallback."""
import hashlib
import hmac
from pathlib import Path
import re
from threading import Lock

from .cognitive_transport import CognitiveReply, CognitiveTransport


class LocalGGUFTransport(CognitiveTransport):
    name = 'local_gguf'

    def __init__(self, model_path, sha256, *, chat_format, n_ctx=4096, max_tokens=256):
        if not re.fullmatch(r'[0-9a-f]{64}', sha256):
            raise ValueError('invalid_gguf_digest')
        if chat_format not in {'chatml', 'llama-2', 'llama-3', 'gemma'}:
            raise ValueError('unsupported_chat_format')
        if type(n_ctx) is not int or not 512 <= n_ctx <= 16384:
            raise ValueError('invalid_context_limit')
        if type(max_tokens) is not int or not 1 <= max_tokens <= min(1024, n_ctx // 2):
            raise ValueError('invalid_output_limit')
        self.path = Path(model_path).expanduser().resolve(strict=True)
        if not self.path.is_file() or self.path.suffix.lower() != '.gguf':
            raise ValueError('invalid_gguf_path')
        self.digest = sha256
        self.chat_format = chat_format
        self.n_ctx = n_ctx
        self.max_tokens = max_tokens
        self._lock = Lock()
        self._model = None
        self._stamp = None

    @property
    def configured(self):
        return self._model is not None

    def health(self):
        return {'ok': self.configured, 'configured': self.configured,
                'provider': self.name, 'model': self.digest,
                'weights_verified_and_loaded': self.configured,
                'network_probe_performed': False}

    def _identity(self):
        s = self.path.stat()
        return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)

    def _load(self):
        before = self._identity()
        if self._model is not None and before == self._stamp:
            return self._model
        self._model = self._stamp = None
        digest = hashlib.sha256()
        with self.path.open('rb') as source:
            if source.read(4) != b'GGUF':
                raise ValueError('invalid_gguf_header')
            source.seek(0)
            for chunk in iter(lambda: source.read(1024 * 1024), b''):
                digest.update(chunk)
        if not hmac.compare_digest(digest.hexdigest(), self.digest) or before != self._identity():
            raise ValueError('gguf_identity_mismatch')
        from llama_cpp import Llama
        model = Llama(model_path=str(self.path), chat_format=self.chat_format,
                      n_ctx=self.n_ctx, n_gpu_layers=0, verbose=False)
        if before != self._identity():
            raise ValueError('gguf_identity_mismatch')
        self._model, self._stamp = model, before
        return model

    def generate(self, messages, *, instructions):
        if not self._lock.acquire(blocking=False):
            return CognitiveReply(False, provider=self.name, error='local_model_busy')
        try:
            if not isinstance(instructions, str) or len(instructions) > 24000:
                raise ValueError('invalid_local_prompt')
            rows = [{'role': 'system', 'content': instructions}]
            for row in messages:
                role = row.get('role')
                content = row.get('content')
                if role not in {'user', 'assistant', 'zoe'} or not isinstance(content, str) or row.get('attachments'):
                    raise ValueError('invalid_local_prompt')
                rows.append({'role': 'assistant' if role == 'zoe' else role, 'content': content})
                if len(rows) > 25 or sum(len(r['content']) for r in rows) > 32000:
                    raise ValueError('local_prompt_capacity')
            if len(rows) == 1 or rows[-1]['role'] != 'user':
                raise ValueError('invalid_local_prompt')
            model = self._load()
            reply = model.create_chat_completion(messages=rows, max_tokens=self.max_tokens,
                                                 stream=False, temperature=0.2)
            choice = reply['choices'][0]
            message = choice['message']
            text = message.get('content')
            if (choice.get('finish_reason') != 'stop' or message.get('tool_calls')
                    or message.get('function_call') or not isinstance(text, str)
                    or not 0 < len(text.strip()) <= 12000):
                raise ValueError('invalid_local_reply')
            return CognitiveReply(True, text=text.strip(), provider=self.name, model=self.digest)
        except Exception:
            self._model = self._stamp = None
            return CognitiveReply(False, provider=self.name, model=self.digest, error='local_model_failed')
        finally:
            self._lock.release()
