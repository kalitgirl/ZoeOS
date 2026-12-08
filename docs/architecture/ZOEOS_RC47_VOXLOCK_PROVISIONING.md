# RC47 — explicit pinned VoxLock provisioning

The new voxlock_provision module imports two pre-existing local ONNX
files or explicitly downloads them from arbazsiddiqui/voxlock,
revision 2413b292bc2c337bfc19a9802aaf3e011e68e9c4, subfolder onnx/v2.
Both independently trusted SHA-256 digests are mandatory. No model
digest has been invented or inferred from a filename.

Example on a trusted connected host (replace placeholders):
    python -m modules.ZoeVoiceGen.voxlock_provision /local/models/voxlock --enroll-sha256 ENROLL_DIGEST --chunk-sha256 CHUNK_DIGEST --download

For a completely local import replace --download with
--source-dir /local/reviewed-assets. The destination must not already
exist; its parent must exist and be trusted. Download mode uses the
existing optional huggingface_hub library with token=False and a
temporary cache. It does not install dependencies or invoke inference.

Both assets are copied with bounded reads and verified before publishing
the complete directory by same-filesystem rename. A cooperative lock
prevents concurrent invocations targeting the same destination. Failed
ordinary operations remove staging files and release the lock. Abrupt
process termination can leave a stale lock or staging directory;
manual inspection and cleanup may be needed. This is not a crash-durable
transaction, defence against malicious concurrent writers, or a hard
bound on the network downloader's temporary disk writes. The local
provision.json records supplied hashes, file sizes and intended revision,
not independently authenticated provenance. No readiness changes.

## Executed checks

Fresh selected fixture /mnt/data/zoe_rc47:
    python -m unittest discover -s tests -q

20 tests passed, including 10 RC46 and 10 RC47 tests. Local import,
explicit download selection (mocked downloader), checksum rollback,
missing assets, network error, existing destination, invalid hashes,
size bound, and cooperative lock exercised. Verified committed blobs:
- voxlock_provision.py: 34eab524f23720cea530bfeae1edd967d1269a5a
- test_voxlock_provision.py: 2ef5f01059b35436bbc0f24bbd2995c84cdb463c

The Hugging Face metadata service returned the public model repository
and Apache-2.0 license tag. Pinned file metadata could not be retrieved
through the available web access; local DNS lookup for huggingface.co
returned no address. No model files or independently trusted digests
were obtained. NumPy and huggingface_hub are present; onnxruntime,
onnx and voxlock are unavailable in this environment. No real model
download, inference, WER, streaming or latency benchmark was executed.
No paid remote compute was launched. No cumulative full-repo test count,
release promotion, model weights committed or production readiness claim.
Next: obtain the exact pinned asset digests and files on a connected
trusted host, install reviewed CPU dependencies, and execute RC45 with
the RC46 candidate before further live integration.
