# RC68 — actual host readiness and model execution blocker

Inspected PR #422 head cdfcbb8221e0d93a479401ac373b1141f606aa03.
Added an offline inventory command to expose missing runtime packages
and configured file presence without loading a model or downloading
anything. Run from the repository root on a trusted provisioned host:

    python -m modules.ZoeVoiceGen.whisper_host_readiness --checkpoint /local/base.en.pt --directory /local/onnx --manifest /local/manifest.json

Paths are examples, not supplied assets. Exit 3 means at least one
profile inventory is incomplete; exit 0 means both inventories have
the basic expected files and distribution metadata, not verified
compatibility, checksums, inference or production readiness. The
native and ONNX RC58 smoke tests remain independently executable.

Actual local execution, not mocked: Python 3.13.5, torch 2.10.0+cpu,
numpy 2.3.5 available. Native whisper absent; ONNX Runtime, Optimum,
Optimum-ONNX and Transformers absent. Inventory executed with no
configured model paths and returned exit 3. Inference and asset
verification flags were false. Exact local script Git blob matched
the committed blob 77deb0559ef7fd6dcc8b2c346eacef0290154794.
Separate environment checks found no standard Whisper/Hugging Face
cache directories, no VoxLock import, and DNS failures resolving
huggingface.co, pypi.org and openaipublic.azureedge.net. Desktop
Commander reported no connected devices.

Next genuine execution: on a trusted connected Mac/Linux host, obtain
reviewed packages and model assets with independent expected hashes
per RC55/56; run inventory, then RC58 native and ONNX smoke separately
on the same authorized mono 16 kHz PCM16 WAV and a silent control.
Follow with RC59 reused-model measurements; RC57 requires additional
VoxLock assets. No model is chosen or installed here; package and
export compatibility require verification on that host. Inventory
does not verify package bytes, dependency completeness, file hashes,
model provenance, ONNX external data, or successful runtime imports.

No mock inference, no new regression-suite pass, no real ASR result,
no paid compute, dependency install, model download, activation or
merge. The next meaningful inference step requires a connected
provisioned host; additional mock layers are not a substitute.
