"""Optional raw-waveform speaker adapter; model contract must be independently verified.
Candidate: https://huggingface.co/kenrunio/transcriber-speaker-onnx
Upstream: https://huggingface.co/speechbrain/spkrec-ecapa-voxceleb
Both declare Apache-2.0; export provenance and runtime parity remain unverified.
"""
from pathlib import Path
from .phoneme_manifest import verified_file
from .speaker_enrolment import SpeakerEnrolment

class OnnxSpeaker:
    def __init__(self, root: Path, relative: str, sha256: str, *,
                 input_name: str, output_name: str, approved: bool = False):
        if approved is not True:
            raise ValueError("Independent model approval required")
        model = verified_file(root,relative,sha256)
        if model.suffix.lower() != ".onnx":
            raise ValueError("Expected ONNX model")
        import onnxruntime as ort
        self.session = ort.InferenceSession(str(model),providers=["CPUExecutionProvider"])
        inputs = self.session.get_inputs()
        if len(inputs)!=1 or inputs[0].name!=input_name or inputs[0].type!="tensor(float)" or len(inputs[0].shape)!=2:
            raise ValueError("Unsupported waveform contract")
        if output_name not in {o.name for o in self.session.get_outputs()}:
            raise ValueError("Missing embedding output")
        self.input_name=input_name
        self.output_name=output_name
        self.model_id="sha256:"+sha256
        self.enrolment=SpeakerEnrolment()

    def embed(self, pcm: bytes, sample_rate: int = 16000):
        import numpy as np
        if sample_rate!=16000 or not isinstance(pcm,bytes) or len(pcm)%2 or not 32000 <= len(pcm) <= 320000:
            raise ValueError("Expected 1–10 seconds of mono 16 kHz PCM16")
        wave=np.frombuffer(pcm,dtype="<i2").astype(np.float32)/32768
        if float(np.sqrt(np.mean(wave**2))) < .003:
            raise ValueError("Insufficient signal energy")
        output=self.session.run([self.output_name],{self.input_name:wave[None,:]})[0]
        if output.shape not in ((1,192),(1,1,192)) or not np.isfinite(output).all():
            raise ValueError("Invalid speaker embedding")
        vector=output.reshape(-1).astype(np.float64)
        norm=float(np.linalg.norm(vector))
        if not np.isfinite(norm) or norm<1e-12:
            raise ValueError("Invalid embedding norm")
        return tuple(float(x) for x in vector/norm)

    def enrol(self, clips, *, consent=False):
        if consent is not True or not 3<=len(clips)<=10:
            raise ValueError("Explicit consent and 3–10 clips required")
        self.enrolment.enrol([self.embed(clip) for clip in clips],model_id=self.model_id,consent=True)

    def evaluate(self, pcm):
        return self.enrolment.evaluate(self.embed(pcm),model_id=self.model_id)

    def clear(self):
        self.enrolment.clear()
