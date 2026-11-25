"""Validate local artifacts against a separately trusted manifest."""
import hashlib
import json
import re
from pathlib import Path
from .onnx_phonemes import ModelContract

def verified_file(root: Path, relative: str, digest: str) -> Path:
    if not isinstance(relative,str) or Path(relative).is_absolute():
        raise ValueError("Expected relative artifact path")
    if not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest):
        raise ValueError("Expected SHA-256 digest")
    root = root.resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Artifact outside root or missing")
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024),b""):
            h.update(block)
    if h.hexdigest() != digest:
        raise ValueError("Artifact integrity mismatch")
    return path

def load_vocabulary(path: Path) -> tuple[str,...]:
    with path.open("rb") as stream:
        data = stream.read(1024*1024+1)
    if len(data)>1024*1024:
        raise ValueError("Vocabulary exceeds size limit")
    def unique(pairs):
        result = {}
        for k,v in pairs:
            if k in result:
                raise ValueError("Duplicate vocabulary token")
            result[k]=v
        return result
    mapping = json.loads(data,object_pairs_hook=unique)
    if not isinstance(mapping,dict) or not mapping:
        raise ValueError("Expected token-to-ID vocabulary")
    if any(not k or type(v) is not int for k,v in mapping.items()):
        raise ValueError("Invalid vocabulary entry")
    if sorted(mapping.values()) != list(range(len(mapping))):
        raise ValueError("Vocabulary IDs must be unique and contiguous")
    return tuple(sorted(mapping,key=mapping.get))

def load_contract(root: Path, manifest: dict) -> tuple[Path,ModelContract]:
    if type(manifest.get("version")) is not int or manifest["version"] != 1:
        raise ValueError("Unsupported manifest version")
    model = verified_file(root,manifest["model"],manifest["model_sha256"])
    vocab = load_vocabulary(verified_file(root,manifest["vocab"],manifest["vocab_sha256"]))
    blank = manifest["blank_id"]
    if type(blank) is not int or not 0 <= blank < len(vocab):
        raise ValueError("Invalid blank ID")
    return model,ModelContract(vocabulary=vocab,blank=blank,
        sample_rate=manifest["sample_rate"],frame_seconds=manifest["frame_seconds"],
        input_name=manifest["input_name"],output_name=manifest["output_name"])
