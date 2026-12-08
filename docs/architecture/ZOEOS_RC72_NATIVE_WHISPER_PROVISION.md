# RC72 — explicit native Whisper checkpoint provisioning

Adds a dependency-free provisioner for the upstream tiny.en checkpoint
already identified in RC69. A trusted host can either import an existing
local file or explicitly download the official HTTPS asset. The expected
SHA-256 is fixed in the command implementation, not learned from the
download. The tool streams at most 100 MiB to a private temporary
directory, checks the full digest, and publishes by hard link without
replacing any existing destination. Requires a trusted writable parent
directory and a filesystem that supports hard links. No checkpoint is
loaded or executed; no automatic dependency installation or live routing.
The network timeout is per blocking operation, not a total deadline.

From the repository root on a provisioned connected host, create a
trusted model directory and explicitly request a download:

    mkdir -p "$HOME/zoe-research-models"
    python -m modules.ZoeVoiceGen.whisper_native_provision "$HOME/zoe-research-models/tiny.en.pt" --download

Alternatively pass --source /path/to/existing/tiny.en.pt instead of
--download. Exit 0 only means verified checkpoint bytes, not inference.
Use a reviewed compatible Python/Whisper/PyTorch environment. Upstream
Whisper's PyPI release 20250625 describes Python 3.8–3.11 compatibility;
Python 3.11 is a candidate. PyTorch's official 2.2 announcement states
2.2.x was the last Intel macOS release; do not silently choose obsolete
PyTorch as a production dependency. Prefer a supported Linux or ARM64
host with a reviewed current CPU runtime. Exact package compatibility
and transitive dependencies have not been tested.

References:
https://pypi.org/project/openai-whisper/
https://pytorch.org/blog/pytorch2-2/
https://github.com/openai/whisper/blob/main/whisper/__init__.py

Extract the RC69 fixture archive to a directory, then run the existing
RC70/71 command with the real installed Whisper version:

    python -m modules.ZoeVoiceGen.whisper_smoke_pair /path/to/fixtures native --checkpoint "$HOME/zoe-research-models/tiny.en.pt" --checkpoint-sha256 d3dd57d32accea0b295c96e26691aa14d8822fac7d9d27d5dc00b4ca2826dd03 --whisper-version VERSION

Execute offline after provisioning. ONNX remains separately provisioned
per RC56; no equivalent ONNX export is selected by this change.

Actual local tests: 6/6 passed in 0.008s, real temporary filesystem
writes, checksum checks, size rejection and existing-file protection;
no model loading. Tested blobs match GitHub:
- 3527bc9c8543555d27b752a150766ae0242b4598
- bb037e1a8afa1a2aa0f46c56cb7d7811c4030cb2
A genuine upstream download attempt returned exit 2 and left no file.
DNS checks failed for PyPI, Hugging Face and the checkpoint hostname.
Both RC69 WAV digests, formats and archive integrity rechecked.
No connected Desktop Commander device; runtime packages remain absent.
Latest inspected RC71 commit adffd9609b5fc2ca26ea1c4b00b57bf3cbd19dd3
had 14/14 failed PR workflows; three sampled job logs returned 404
and job steps were absent. Root cause unknown. No rerun or paid compute
started, no genuine inference, full regression suite, deployment or
merge claimed. The next genuine milestone requires a supported
networked host or pre-provisioned trusted files and dependencies.
