# ZoeSpeech RC17 — personalised endpoint listening

The shared endpoint detector accepts allowlisted timing and sensitivity
profiles. Both live engines receive a copy of the browser-local setting
for the next capture; the local recogniser still enables automatic
endpoint detection only in conversation mode.

Timing presets (initial silence / maximum after qualifying pauses):
- quick: 0.9 / 2.1 seconds
- balanced: 1.2 / 2.4 seconds (existing default)
- patient: 2.0 / 3.2 seconds

Sensitivity presets affect endpoint energy classification only:
- sensitive: 0.004 RMS
- normal: 0.008 RMS (existing default)
- noisy: 0.016 RMS
- adaptive: default threshold until 50 initial sub-threshold 10 ms
  frames have been observed. Use four times the median frame energy,
  bounded between the normal and noisy thresholds. Freeze on the first
  normal-threshold active frame or after 50 frames. Discard observations
  once frozen. This does not reliably distinguish speech from noise.

ChatBox local commands:
- /listen show
- /listen timing quick|balanced|patient
- /listen sensitivity sensitive|normal|noisy|adaptive
- /listen reset

Commands change only the current browser's preference, not the model or
owner memory. They do not submit a chat request, store audio, identify
speakers or change voice-confirmed submission rules. Browser localStorage
contains only the two enumerated choices; reset restores defaults.
Storage failure leaves a session-only setting. The noise estimate is
per capture and is not persisted. Manual stopping and capture limits
remain in place. The separate local transcription window classifier,
speech recognition, wake detection and barge-in thresholds are unchanged.
An energy gate can mistake speech and noise; loud initial noise can
freeze adaptation early, and quieter voices may be missed in noisy mode.
This is user-selectable timing, not learned speaker identification or a
trained noise suppressor.

## Validation

Executed locally with Node 22.16.0:
18 endpoint tests passed (nine existing, nine new). Exact tested Git blobs:
- zoespeech-endpoint.js: 76bcf3921a8a7687fb9464efac38655ac65fcf21
- test zoespeech_listening_profile.test.js: 1c7f99f25d9a44440a944f98f07158b936984aaf

Combined staged RC16 source subset plus new endpoint tests:
125 Python and 35 Node tests passed, 160 total, zero failures or skips.
Run node --test tests/zoespeech_endpoint.test.js tests/zoespeech_listening_profile.test.js
in the full repository for the endpoint checks. Previously documented
mocks and isolated strategy fixture remain in the combined subset.
Browser commands and storage, live-engine wiring, real microphone
accuracy, full runtime and CI are not validated by these tests.
No new paid service, dependency, merge or deployment.
