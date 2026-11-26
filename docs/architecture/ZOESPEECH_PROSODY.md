# ZoeSpeech RC4 — optional acoustic context

Local NumPy analysis of decoded PCM16 at 16 kHz uses 40 ms frames,
normalised autocorrelation, energy thresholding and internal silence gaps.
Outputs are median pitch, 10th–90th percentile pitch spread (when sufficient
periodic frames), RMS dBFS, active fraction, internal gaps of at least 200 ms,
window duration and recognised words per minute. These are approximate
signal descriptors, not validated speech emotion, speaker identity or
hesitation classification. Pitch is omitted when there is insufficient
periodicity. Device gain and noise can change measurements.

Enable with ZOEOS_SPEECH_PROSODY=1. Analysis is local, optional, and limited
to local live transcription windows; failure leaves transcription intact.
The browser carries only the final text-bearing window's descriptors
for a successfully completed untouched draft, for up to 60 seconds.
Voice-send consent remains unchanged. Typed edits invalidate the hint.
To supply them to the cognitive model, additionally set
ZOEOS_SPEECH_PROSODY_MODEL_CONTEXT=1. This requires owner authorization.
A remote configured cognitive provider may receive those numeric descriptors;
leave the second switch off to prevent that. Incoming descriptors are
untrusted, validated against bounded numeric schema, and explicitly not
authority. No new external API or acoustic archive. The memory store
records dialogue as before, never acoustic descriptors or an inferred mood.
No score promotion based on loudness, pitch, or pace. No cross-window
prosody aggregation or actual audio emotion inference.

Local tests: seven passed with NumPy 2.3.5, covering generated tones
(100, 180, 250 Hz), silence, internal pause, transcript pace, seeded noise,
relative loudness, invalid PCM and malformed client descriptors. Exact
tested Git blobs: eb6ede908f4504ce9719ec078b209b17817cdd60 (module) and
db1c8f1f9b61a561b63d02344e5d38044f413002 (tests).

Run: python -m unittest discover -s tests -p test_zoespeech_prosody.py -v

Synthetic tests are not human speech validation. The server/browser/model
wiring has not undergone end-to-end testing. Full CI, real microphone
evaluation, ONNX Runtime verification and general semantic memory
remain outstanding. Draft only.
