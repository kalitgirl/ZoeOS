# RC41 — acoustic signal quality

The browser acoustic-interruption detector now rejects missing, empty,
non-finite, out-of-range and oversized packets before calibrating or
accumulating interruption evidence. Processing is bounded to 300 ms
of samples per packet, including the existing 2048-sample worklet
packet at the lowest supported sample rate. At least five percent of
samples at or above 0.98 absolute amplitude is treated as saturation.
Rejected packets reset the sustained energy run and do not update
calibration or the background estimate. Missing sample payloads in
the worklet callback are passed to the rejection path. The existing
energy threshold, 650 ms calibration, 350 ms sustained-energy target,
browser echo-cancellation requirement, opt-in and manual interruption
are unchanged.

This is conservative signal-quality gating, not speaker identification,
voice activity classification, reference-audio echo subtraction or
verified self-voice rejection. Ordinary sustained noise or playback
echo can still trigger. Genuine speech with clipping may be missed.
The block duration and saturation limits are engineering choices
requiring real-device validation. No audio is retained by this monitor.

## Fresh verification

Copied RC40 focused fixture into /mnt/data/zoe_rc41 and added ten
new tests plus the original five detector tests, whose local blob
matches the existing repository file. Executed:

    node --check zoeos_ui/web/zoespeech-barge-in.js
    node --test tests/*.test.js
    python -m unittest discover -s tests -q

35 JavaScript and 40 Python tests passed, 75 total. The ten new
tests cover sustained clipping, interruption continuity after invalid
samples, calibration integrity, exact clipping fraction, packet bounds
and low sample-rate compatibility. The signals are synthetic; browser
hardware and real echo rejection have not been measured.

Exact tested and committed blobs:
- zoespeech-barge-in.js: f73dfb9e3a1327c962722be5866a9cb35ef5026d
- zoespeech_signal_quality.test.js: a833d874d8312afbe2117139eb3151cadbdb1e4f

The fixture is a selected subset, not full repository validation.
No new paid APIs, dependencies, merge or deployment.
