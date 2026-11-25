# RC51 — isolation integration stabilisation

## Hosted CI triage

At commit 2c13c8ad8f8d038387626832648a12f36c5b1cf1 the
first page of PR-triggered workflow runs contained 13 failures.
Inspected four representative jobs: research offline-tests
139579463995, runtime smoke 139579464041, Studio contracts
139579463900, source snapshot 139579463993. All returned empty
step arrays and job log HTTP 404 BlobNotFound. The failure cause
cannot be established from these results; no infrastructure,
billing or source-code root cause is asserted.

The existing Studio workflow (blob a816d9242fb326c4cb48d840fbdf9a235ab9633d)
runs test_zoevoicegen_studio*.py, not the RC46–50 VoxLock tests.
Added a separate narrow PR/manual workflow, ZoeVoiceGen VoxLock
offline contracts, to compile and execute test_voxlock_*.py using
Python 3.13, NumPy 2.3.5 and huggingface_hub 1.16.1 (the directly
tested versions, not a full transitive dependency lock).
Checkout permissions are read-only; credentials not persisted.
Dependency installation requires package-index access; HF_HUB_OFFLINE
prevents normal Hugging Face Hub network operations, not a complete
network sandbox. No weights, real ONNX runtime, or paid external
compute are requested. Existing workflow gates are unchanged.

## Fresh exact-source local regression

Reconstructed a selected fixture in /mnt/data/zoe_rc51 with all
five complete RC46–50 VoxLock source files and five test files from
the reviewed branch. Verified every Git blob hash against the
repository (not the previous extracted helper stubs). Python 3.13.5,
NumPy 2.3.5, huggingface_hub 1.16.1. Ran:
    HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 python -m compileall -q modules/ZoeVoiceGen/voxlock_*.py tests/test_voxlock_*.py
    HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 python -m unittest discover -s tests -p 'test_voxlock_*.py' -v

50 tests passed in 0.322 seconds. These are adapter and mock engine
contract tests, not genuine model quality or full-repository validation.
The workflow definition was added to the branch but hosted execution
must be verified separately. No existing failure is marked fixed.

## Remaining blockers

Local DNS for huggingface.co still fails. onnxruntime, onnx and
voxlock are absent. Model weights and independently trusted expected
digests remain unavailable. No model installation, genuine inference,
live latency validation, production activation, merge or deployment.
Prioritize obtaining accessible runner logs and provisioning the
reviewed model assets on a connected host before expanding live
integration.
