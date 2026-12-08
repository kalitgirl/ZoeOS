# RC90 — audio-derived mouth opening preparation

Adds a bounded RMS mouth-opening envelope calculated directly from an
existing PCM16 WAV. Mono or stereo, 8–48 kHz, at most 60 seconds and
1500 frames of 40 ms each. Rational frame boundaries avoid sample-rate
drift; a fixed noise floor maps quiet frames to zero. The values are
amplitude cues, not phoneme or viseme recognition. The existing native
TTS route returns optional mouth_envelope metadata only when requested
with mouth_envelope=true (JSON boolean). Existing artifact resolution
is reused. Unsupported or missing audio yields null rather than
breaking synthesis. No new synthesis provider, audio conversion or
download. The HTTP route was inspected, not executed in the full app.

Adds planMouth(opening, authoring) to the existing facial parameter
mapper. It only requests ParamMouthOpenY through existing authoring
checks, not eye, eyelash, brow or mouth-form changes. It returns
renderer_verified=false. The existing inactive draft mouth target
remains blocked. No rig assets, renderer allowlist or browser
playback path changed. Playback-clock interpolation and actual
character deformation are future work.

Local evidence (Python 3.13.5, Node 22.16.0):
- python -m unittest discover -s tests -v: 8/8 passed in 0.030s,
  actual temporary PCM WAV files, mock artifact registry only.
- node --test tests/live2d_facial_parameters.test.js: 6/6 passed,
  89.144537 ms, actual mapper and synthetic authoring fixtures.
- A real local eSpeak en-GB generated WAV of "Hello Zoe. This is a
  mouth movement test." measured 2784.807 ms, 70 frames, 50
  nonzero frames and peak 1.0. This is synthetic speech, not Zoe's
  trained voice. No real recognition or model inference was performed.
Tested and committed Git blobs:
- 7a7c88ff4cae9f4b1ca7985c7c07d8278fddd39c
- c9e90e14ade40be8bdc6215e05f5750f52fe15c8
- 7f1fb3ea24bc4c57599a850ecc8c98ad4515d1ba
- 95b437ea03e05fc0a84a309fa7beee0c74815950

Existing runtime CI job now includes these tests; hosted results
not verified. No paid services, mandatory dependency, production
activation or merge. Next: validate envelope timing in playback
with explicit availability and neutral reset, then integrate into
a verified canonical mouth renderer without modifying lash artwork.
