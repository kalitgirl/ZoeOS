"""Experimental local Whisper ONNX adapter using Optimum ONNX Runtime.

No export, model download or remote custom code at runtime.
"""
import importlib.util
from pathlib import Path


def prerequisites(directory):
    if not directory:
        return False
    root = Path(directory).expanduser()
    try:
        return root.is_dir() and all(
            (root / name).is_file() and (root / name).stat().st_size > 0
            for name in ("config.json", "preprocessor_config.json", "encoder_model.onnx", "decoder_model.onnx")
        ) and all(importlib.util.find_spec(name) is not None for name in ("optimum", "onnxruntime", "transformers"))
    except (OSError, ImportError, ValueError):
        return False


class OnnxWhisper:
    def __init__(self, directory):
        if not prerequisites(directory):
            raise RuntimeError("onnx_whisper_not_configured")
        from optimum.onnxruntime import ORTModelForSpeechSeq2Seq
        from transformers import AutoProcessor
        root = str(Path(directory).expanduser().resolve())
        self.processor = AutoProcessor.from_pretrained(
            root, local_files_only=True, trust_remote_code=False)
        self.model = ORTModelForSpeechSeq2Seq.from_pretrained(
            root, provider="CPUExecutionProvider", local_files_only=True,
            trust_remote_code=False, export=False, use_cache=False)

    def transcribe(self, pcm, *, language="en", **kwargs):
        features = self.processor(pcm, sampling_rate=16000, return_tensors="np")
        tokens = self.model.generate(
            input_features=features.input_features,
            language=language, task="transcribe", max_new_tokens=256)
        texts = self.processor.batch_decode(tokens, skip_special_tokens=True)
        if not texts or not isinstance(texts[0], str):
            raise RuntimeError("onnx_whisper_invalid_response")
        return {"text": texts[0].strip()}
