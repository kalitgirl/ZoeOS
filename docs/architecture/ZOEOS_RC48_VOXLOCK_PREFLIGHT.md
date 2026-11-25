# RC48 — upstream model provenance and CPU inference preflight

Explicit upstream metadata discovery:
    python -m modules.ZoeVoiceGen.voxlock_preflight discover

This invokes the existing Hugging Face client's list_repo_tree at the
exact RC47 repository, revision and ONNX subfolder, with token=False.
Both expected assets must have consistent positive bounded sizes and
valid LFS SHA-256 metadata. Missing, duplicate or inconsistent rows
are rejected. The returned hashes are upstream-reported review inputs,
not independent provenance or authorization. No file download or
automatic provisioning takes place. Inspect model licensing and
independently verify the digests before passing them to RC47.

After trusted local provisioning and dependency installation:
    python -m modules.ZoeVoiceGen.voxlock_preflight smoke /local/models/voxlock mixture.wav enrollment.wav --enroll-sha256 ENROLL_DIGEST --chunk-sha256 CHUNK_DIGEST

The smoke command checks local digests and bounded PCM input, snapshots
the authorised WAV samples into a temporary directory, and invokes
the actual RC46 candidate CLI with a 45-second subprocess timeout.
It verifies the returned model identifiers and digests, reads an
aligned output, and reports input/output fingerprints, silence,
wall time and real-time factor (including worker startup). A silent
output is recorded but not a quality pass. This is only an inference
contract smoke check, never an isolation accuracy test. The RC45
held-out benchmark and real-device evaluation remain required.
The trusted worker is not sandboxed; offline execution and provenance
are not independently attested. Temporary cleanup is not secure erasure
or a guarantee of descendant process termination. No live readiness
or production configuration is changed.

## Executed local checks

Fresh selected fixture /mnt/data/zoe_rc48:
    python -m unittest discover -s tests -v

10 new tests passed (0.219 seconds). The fixture includes the relevant
unchanged RC46 file verification and WAV reading functions and RC47
constants; it is not a complete checkout. Tests mock upstream tree
metadata and the candidate subprocess, exercise real temporary WAV
files, and cover revision selection, missing/duplicate/malformed
metadata, size mismatch, model digests, timeouts, input silence and
cleanup. The two new files match their tested Git blob hashes:
- voxlock_preflight.py: 29114d2a834e9782834410118aa75ce82c9125a3
- test_voxlock_preflight.py: 8aaf03f2e6c7ffdda4dee4b0fa29b14e135df983

NumPy and huggingface_hub are installed. The installed client's
signature and RepoFile/BlobLfsInfo fields were inspected. Local DNS
resolution for huggingface.co failed again; an explicit web attempt
to access the pinned file tree was also unsuccessful. No genuine
file digests, weights, ONNX Runtime, ONNX package or VoxLock package
were obtained. No real model execution, performance measurement,
full regression suite, paid remote compute, dependency installation,
model downloads or release promotion. Next use a connected trusted
host for actual discovery, provisioning and inference; do not mistake
further adapter tests for removal of this external blocker.
