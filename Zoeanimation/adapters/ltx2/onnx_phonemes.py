"""Optional local ONNX CTC inference. Requires a separately verified model."""
from dataclasses import dataclass
from pathlib import Path
import math
from .ctc_decode import decode

@dataclass(frozen=True)
class ModelContract:
    vocabulary: tuple[str,...]
    blank: int
    sample_rate: int = 16000
    frame_seconds: float = .02
    input_name: str = "input_values"
    output_name: str = "logits"

class OnnxPhonemes:
    def __init__(self, model: Path, contract: ModelContract, *, licence_verified: bool = False):
        if licence_verified is not True:
            raise ValueError("Model licence must be verified before loading")
        if not model.is_file() or model.suffix.lower() != ".onnx":
            raise ValueError("Local ONNX model required")
        if type(contract.sample_rate) is not int or contract.sample_rate <= 0:
            raise ValueError("Invalid model sample rate")
        if not math.isfinite(contract.frame_seconds) or contract.frame_seconds <= 0:
            raise ValueError("Invalid frame duration")
        decode((),contract.vocabulary,contract.blank,contract.frame_seconds,1)
        import onnxruntime as ort
        self.contract = contract
        self.session = ort.InferenceSession(str(model),providers=["CPUExecutionProvider"])
        inputs = self.session.get_inputs()
        if len(inputs) != 1 or inputs[0].name != contract.input_name or inputs[0].type != "tensor(float)" or len(inputs[0].shape) != 2:
            raise ValueError("Unsupported ONNX input signature")
        if contract.output_name not in {o.name for o in self.session.get_outputs()}:
            raise ValueError("Missing configured logits output")

    def recognize(self, pcm: bytes, sample_rate: int):
        import numpy as np
        c = self.contract
        if sample_rate != c.sample_rate or not pcm or len(pcm)%2:
            raise ValueError("Expected mono PCM16 at configured sample rate")
        duration = len(pcm)/(2*sample_rate)
        if duration > 30:
            raise ValueError("Audio chunk exceeds 30 seconds")
        wave = np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768.0
        logits = self.session.run([c.output_name],{c.input_name:wave[None,:]})[0]
        if logits.ndim != 3 or logits.shape[0] != 1 or logits.shape[2] != len(c.vocabulary) or not np.isfinite(logits).all():
            raise ValueError("Invalid model logits")
        ids = tuple(int(i) for i in logits[0].argmax(axis=-1))
        return decode(ids,c.vocabulary,c.blank,c.frame_seconds,duration)
