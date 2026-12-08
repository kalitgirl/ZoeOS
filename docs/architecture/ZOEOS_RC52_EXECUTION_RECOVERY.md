# RC52 — execution recovery handoff

## Evidence, not a root-cause claim

Reviewed PR #422 at 36649bff14b6286555e7a35d04ffcec24492c674.
All 14 returned PR-triggered workflow runs failed. The dedicated
VoxLock run 45721650982, job 139581204113, returned an empty steps
array and HTTP 404 BlobNotFound for logs. The VoxLock, source snapshot
and Studio runs returned no artifacts. Combined status responses for
the head and base contained no individual legacy status records.
This does not establish a billing, runner, dependency or source failure.

Local Python 3.13.5, NumPy 2.3.5 and huggingface_hub 1.16.1 were
available; onnxruntime, onnx and voxlock were absent. DNS lookup for
huggingface.co and pypi.org failed. The pinned Hugging Face tree/API
was inaccessible through the available web access. No trusted asset
digests, model files or actual inference were obtained.

Reverified all ten complete RC46–50 source/test files against the
reviewed head's Git blobs. The portable selected-source kit passed
all 50 offline contract tests in 0.330 seconds. No production code
change, added simulated capability or hosted pass is claimed.

## Connected-host recovery order

1. Inspect the actual Actions run and account/runner settings:
   https://github.com/kalitgirl/ZoeOS/actions/runs/45721650982
   If logs are unavailable, recover runner diagnostics before
   attributing a cause. Do not disable gates or change billing.
2. On a trusted connected Mac/Linux host, check out the exact PR
   revision and use Python 3.13 in an isolated environment. Install
   reviewed test dependencies numpy==2.3.5 and huggingface_hub==1.16.1.
   Run:
       HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 python -m unittest discover -s tests -p 'test_voxlock_*.py' -v
3. Explicitly retrieve metadata:
       python -m modules.ZoeVoiceGen.voxlock_preflight discover
   Independently review the pinned revision, model terms, file
   sizes and SHA-256 values. Never invent expected digests.
4. Provision the reviewed model files and compatible CPU runtime
   using RC47 and RC46. Use distinct, authorised 16 kHz PCM16
   mixture/enrolment WAV files kept outside the repository.
5. Run the RC48 genuine inference smoke and RC50 batch/stream
   comparison on the same exact model hashes. Use an externally
   enforced offline environment, and a timeout for the benchmark.
6. Execute RC45 held-out quality evaluation with the full checkout;
   measure ASR WER and real-device latency separately. Do not enable
   live isolation on the basis of adapter tests or parity alone.

A portable selected-source ZIP was prepared separately for the
project owner, with checksums, requirements, runbook and actual
contract test output. It is not a model package or full checkout.
No paid remote compute, rerun of hosted jobs, installation, merge
or production activation was performed. Until the environment
blocker is removed, further live integration is deferred.
