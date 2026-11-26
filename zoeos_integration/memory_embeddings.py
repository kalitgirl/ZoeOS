"""Experimental local sentence embedding adapter; explicit provisioning only."""
from pathlib import Path
import math
import os


def cosine(left, right):
    if not left or len(left) != len(right):
        raise ValueError("invalid_embedding_dimensions")
    if not all(math.isfinite(x) for x in (*left, *right)):
        raise ValueError("nonfinite_embedding")
    a = math.hypot(*left)
    b = math.hypot(*right)
    if not a or not b:
        return 0.0
    return max(-1.0, min(1.0, sum((x/a)*(y/b) for x,y in zip(left,right))))


class LocalEmbeddings:
    """For provisioned BERT-style ONNX encoders with mean pooling."""
    def __init__(self, directory, *, threads=None):
        if threads is None:
            threads = max(1, min(2, (os.cpu_count() or 1)//2))
        if type(threads) is not int or not 1 <= threads <= 4:
            raise ValueError("invalid_embedding_threads")
        root = Path(directory).expanduser().resolve()
        if not (root / "model.onnx").is_file() or not (root / "tokenizer.json").is_file():
            raise ValueError("local_embedding_model_missing")
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        options.add_session_config_entry("session.inter_op.allow_spinning", "0")
        self.session = ort.InferenceSession(str(root / "model.onnx"),
                                            sess_options=options,
                                            providers=["CPUExecutionProvider"])
        self.inputs = {x.name for x in self.session.get_inputs()}
        if not {"input_ids", "attention_mask"} <= self.inputs or not self.inputs <= {"input_ids", "attention_mask", "token_type_ids"}:
            raise ValueError("unsupported_embedding_inputs")

    def encode(self, text):
        if not isinstance(text, str) or not text.strip() or len(text)>8192:
            raise ValueError("invalid_embedding_text")
        import numpy as np
        token = self.tokenizer.encode(text)
        values = {"input_ids": token.ids, "attention_mask": token.attention_mask,
                  "token_type_ids": token.type_ids}
        feed = {k: np.asarray([values[k]], dtype=np.int64) for k in self.inputs}
        hidden = self.session.run(["last_hidden_state"], feed)[0]
        mask = np.asarray(token.attention_mask, dtype=np.float32)
        if hidden.ndim != 3 or hidden.shape[:2] != (1, len(mask)) or not mask.sum():
            raise ValueError("invalid_embedding_output")
        vector = (hidden[0] * mask[:, None]).sum(axis=0) / mask.sum()
        norm = np.linalg.norm(vector)
        if not np.isfinite(norm) or norm <= 0:
            raise ValueError("invalid_embedding_norm")
        return (vector / norm).tolist()
