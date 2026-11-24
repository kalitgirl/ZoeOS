"""Experimental MFCC ONNX candidate detector with mandatory local confirmation."""
import hashlib
import io
import math
import os
from pathlib import Path
import re
import wave
from collections import deque

MODEL_SHA256 = '2ae7d9343c80fdc68ac9de337c57068ba2d7c36ec5a379fae8fce7573ad7c4ae'
RATE = 16000
HOP = 320
THRESHOLD = .345


def model_path():
    return Path(os.environ.get('ZOEOS_WAKE_MODELS', '~/.local/share/zoespeech/wake')).expanduser() / 'hey_zoe_mfcc.onnx'


def trusted(path):
    try:
        return path.is_file() and path.stat().st_size == 1847 and hashlib.sha256(path.read_bytes()).hexdigest() == MODEL_SHA256
    except OSError:
        return False


def phrase(text):
    return isinstance(text, str) and bool(re.fullmatch(r'hey\s+zo[eë]y?', re.sub(r'[^\w\s]', ' ', text).strip(), re.I))


def confirm(samples):
    from zoeos_integration import zoespeech_local
    import numpy as np
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as output:
        output.setnchannels(1); output.setsampwidth(2); output.setframerate(RATE)
        output.writeframes(np.clip(samples * 32768, -32768, 32767).astype('<i2').tobytes())
    try:
        result = zoespeech_local.transcribe(buffer.getvalue())
    except RuntimeError as exc:
        if str(exc) in {'speaker_not_matched', 'speaker_audio_too_short', 'local_whisper_busy', 'speaker_filter_busy'}:
            return False
        raise
    return phrase(result.get('text'))


class Detector:
    def __init__(self, score, verify, threshold=THRESHOLD):
        self.score, self.verify, self.threshold = score, verify, threshold
        self.history = deque(maxlen=5)
        self.segment = None
        self.above = self.quiet = self.cooldown = 0
        self.noise = .005
        self.fired = False

    def push(self, pcm):
        import numpy as np
        if len(pcm) != 1280:
            raise ValueError('invalid_mfcc_frame')
        if self.fired:
            return False
        for block in np.asarray(pcm, dtype=np.float64).reshape(-1,HOP) / 32768.0:
            rms = float(np.sqrt(np.mean(block**2)))
            if self.cooldown:
                self.cooldown -= 1
                continue
            if self.segment is None:
                self.history.append(block.copy())
                voice = rms > max(.017,self.noise*2.8)
                self.above = self.above + 1 if voice else 0
                if not voice:
                    self.noise = .99*self.noise + .01*rms
                if self.above >= 2:
                    self.segment = list(self.history)
                    self.history.clear(); self.quiet = 0
            else:
                self.segment.append(block.copy())
                self.quiet = self.quiet + 1 if rms < max(.014,self.noise*2.1) else 0
                if self.quiet >= 13 or len(self.segment) >= 150:
                    audio = np.concatenate(self.segment)
                    self.segment = None; self.above = self.quiet = 0
                    if len(audio) < RATE*.25:
                        continue
                    score = float(self.score(audio))
                    if not math.isfinite(score) or not 0 <= score <= 1:
                        raise ValueError('invalid_mfcc_score')
                    if score >= self.threshold:
                        self.cooldown = 50
                        if self.verify(audio):
                            self.fired = True
                            return True
        return False


def load(path=None, verify=confirm):
    import cv2
    import numpy as np
    from zoeos_integration.zoespeech_mfcc_features import feature
    path = path or model_path()
    if not trusted(path):
        raise ValueError('untrusted_mfcc_model')
    net = cv2.dnn.readNetFromONNX(str(path))
    def score(samples):
        vector = feature(samples).astype(np.float32).reshape(1,385)
        net.setInput(vector)
        return float(net.forward().item())
    return Detector(score, verify)
