# RC44 — opt-in target-speaker isolation bridge

ZoeSpeech's local transcription path can now invoke an explicitly
provisioned local ZoeVoiceGen-compatible command after bounded ffmpeg
decoding and before the existing speaker filter and ASR. Disabled by
default. A failure rejects the transcription instead of silently
substituting the mixed recording.

Host-only configuration:
- ZOEOS_SPEECH_TARGET_ISOLATION=1
- ZOEOS_SPEECH_ISOLATION_COMMAND (trusted local executable and arguments)
- ZOEOS_SPEECH_ISOLATION_MODEL (expected result model identifier)
- existing enabled and configured ZOEOS_SPEAKER_FILTER and reference.

The command must support the existing ZoeVoiceGen --health,
--request and --output CLI protocol. RC44 additionally requires
health.ok, operations.voice_isolation.ready,
operations.voice_isolation.target_speaker_extraction_ready and
operations.voice_isolation.offline_ready to be literal true. Its
operation result must report ok=true, operation=voice_isolation,
the expected model identifier and target_speaker_extraction=true.
These are a trusted host backend contract, not independent attestation.
The inspected immutable v1.3 backend only advertises
target_reference_supported, not these readiness fields; RC44
intentionally refuses that legacy health response. No real backend
implementation was upgraded or installed by RC44. Do not add these
flags without separately validating real target extraction and offline
operation.

The adapter requests mode=target, 16 kHz, cleanup=false and
keep_intermediates=false, with private temporary source, reference,
request and output files. The original reference uses the existing
5–30 second PCM contract. Output must be non-silent mono PCM16 WAV,
16 kHz and exactly the input frame count, with bounded reads.
Temporary directory cleanup runs after success or failure; this is
not secure erasure or a guarantee against a trusted child keeping copies.
The command has 10 seconds for health and 45 seconds for processing;
the metadata parser reads at most 64 KiB and rejects duplicate keys.
Single-flight processing prevents simultaneous isolation commands.
No HTTP fallback, no automatic downloads, no changes to the voicegen
release pointer or cloud configuration. The explicitly configured child
is not sandboxed; the host must review it and enforce offline operation.
Child process descendants and total filesystem writes are not independently
bounded by the parser. No independent quality, latency or isolation
readiness claims. Configuration reports prerequisites only and does
not perform a backend probe or advertise verified readiness.

## Executed verification

Copied the RC43 selected fixture to /mnt/data/zoe_rc44.
Ran:
    python -m unittest discover -s tests -p 'test_*.py' -q
    node --test tests/*.test.js

70 Python tests (17.449 seconds) and 35 JavaScript tests passed
(105 total). Ten new tests exercise a real temporary Python CLI
worker and WAV files, legacy and offline readiness rejection,
single-flight admission, timeout handling, invalid output/model/fallback
metadata, temporary cleanup and the actual local ASR call site's
isolation-before-matching ordering with mocked ffmpeg/model/filter.
The subprocess worker generates synthetic PCM, not separated speech.
Exact locally tested and committed source/test blobs:
- zoespeech_isolation.py: 9a7361e0b0900849639f2ae74714fa13e193089a
- zoespeech_local.py: 57d06e156459cb0d867ca5cfec95aad686e7644e
- test_target_isolation.py: ff42a9844f6efd6f8bca94bd75ca616b463ff186

The selected fixture is not a full checkout. Real model extraction,
speaker accuracy, native/browser integration and full CI remain
unverified. No additional paid requests, dependencies, model downloads,
merge or deployment.
