# ZoeVoiceGen Voice Studio M1

Voice Studio 0.1.0 lives inside ZoeOS. The existing ZoeVoiceGen engine remains
version 1.3, selected by `../CURRENT.json`. This is the single canonical voice
workline, not another app or another voice model release.

## Use

Start ZoeOS normally, open **Voice Studio** in its top bar, create a named profile,
and acknowledge that the voice is yours or used with permission. Add at least
two separate recordings of that voice. Check readiness, confirm the recordings
contain one isolated voice, approve the local job, then start training.

The host computer runs training. A phone only controls the interface. The job
list supports progress, cancellation, resume to a larger total epoch count, and
validated preview playback. Choose a checkpoint, then **Use in ChatBox
conversion** to apply it to the existing audio-attachment workflow. **Use system
default instead** clears that persistent selection.

## What is implemented

- Persistent named profiles and active-profile selection.
- Chunked recording uploads: 64 MiB per recording, 1 GiB per profile, with audio
  stream validation, hashing, duplicate rejection, and recording removal.
- Local CPU engineering VC training through the verified engine, with noise
  cleanup and a validation split by original recording rather than adjacent clips.
- Durable job records, resumable checkpoints, cancellation, and explicit
  interrupted state after a server restart. Restart does not silently resume jobs.
- Profile-scoped conversion without changing process-wide backend settings.
- Checkpoint and output verification, provenance, and validated preview WAVs.
- Metadata-only export for untrained profiles; data-only Safetensors weight
  export for trained `.zvoice` profiles. Recordings and optimiser state are not
  exported. Foreign pickled checkpoint packages are rejected.
- Same-origin checks and per-server anti-CSRF tokens for Studio mutations.

## Quality and deployment boundaries

The available training preset is **engineering quality**: MFCC + pYIN +
Griffin-Lim, at 44.1 kHz. Successful training proves the workflow, not natural
speech, singer likeness, or production quality. Imported and newly trained
voices remain explicitly unreviewed.

This Studio does not yet offer production HQ training or native TTS training.
Existing isolation, TTS, Quick Clone and external backends remain separate
operations with their existing readiness requirements. Training cleanup is not
music separation or overlapping-speaker extraction: isolate those sources first.

Selected-profile conversion currently uses default engineering settings only.
A target reference, pitch/formant change, or retrieval setting is rejected rather
than silently ignored. Clear the selected profile to use an existing external
backend with those capabilities.

The local interface is not a multi-user hosting service. Anti-CSRF checks are
not authentication. Host names are restricted to loopback and the explicit bind
address. For a trusted LAN name or reverse proxy, set
`ZOEVOICEGEN_STUDIO_ALLOWED_HOSTS` to an explicit comma-separated hostname list;
this does not add authentication or make public hosting safe. Do not expose it publicly without access controls and a
separate hosting/security review. Actual iPhone/Safari behavior has not yet been
validated on a physical device.

## Dependencies and tests

Install FFmpeg (including ffprobe) on the host. The direct Python dependencies
used for the engineering verification are recorded in
`requirements-engineering.txt`. Python 3.13 was used for the local numerical
smoke test; platform-specific installation still needs testing. Installing the
requirements does not fetch pretrained voice models.

From the ZoeOS repository root:

```sh
python -m unittest discover -s tests -p 'test_zoevoicegen_studio*.py' -v
python tests/smoke_test_zoevoicegen_studio_engineering.py
```

The first command is the fast module/HTTP contract suite and needs no pretrained
models. The second is an opt-in real CPU train/validate/convert/export/import/
resume/cancel test using synthetic harmonic signals, not a cloned person's voice.

The module reconstructs the selected archived engine and verifies its original
SHA-256 before use. The recovery repairs corrupted transport parts but does not
change the engine archive or its checksum. Runtime data belongs under
`.zoeos_runtime/voicegen/studio/`, not in Git.

## Review hardening

Training currently requires a POSIX host (Linux or macOS). A parent-lifetime
pipe guard terminates the training process group, including subprocesses, if
ZoeOS crashes. A held worker lease prevents restart reconciliation from marking
a still-running worker idle. Restart waits briefly for release or fails closed.

Prepared recording copies, segments and feature files are ephemeral: completed,
failed and cancelled jobs remove them, restart removes abandoned copies after
worker reconciliation, and recording removal purges older prepared copies for
that profile. Original recordings remain until explicitly removed. Generated
previews, checkpoints and outputs have separate retention and are not erased
by removing one source recording.

Selected-profile conversion passes isolated audio through the existing voice
isolation pipeline in cleanup mode before inference. This bounded engineering
path never auto-downloads optional separation weights. Remove music and competing
voices with the separately configured ZoeIsolate operation first; cleanup is not
music or overlapping-speaker separation. Failed portable imports roll back their
new profile and job rather than leaving dangling checkpoint references.
