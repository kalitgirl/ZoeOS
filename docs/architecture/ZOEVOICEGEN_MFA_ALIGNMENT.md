# ZoeVoiceGen — optional MFA final-speech alignment (engineering)

## Status and boundaries

The Studio can now **optionally invoke an externally installed Montreal Forced
Aligner (MFA)** on a provenance-verified **final converted WAV**, not on the
pre-conversion synthetic TTS source. This is not enabled in the browser or
production HTTP API. No voice model, dictionary, acoustic model or recording is
downloaded automatically. The tests use a **mock executable**, not real MFA.

The adapter requires a local MFA executable, a pronunciation dictionary, and
an acoustic model chosen and installed by the operator. It accepts only
16-bit PCM WAV (8–96 kHz, mono/stereo, at most 120 seconds and 60 MB), a
single-line transcript, and long-form Praat TextGrid with a 'phones' interval
tier using ARPAbet. Unknown inventories, invalid intervals, silence-only output
and missing assets fail closed. MFA's 'spn' (unrecognised speech) is left as a
neutral gap, **not** relabelled as a confident phoneme.

## Example for trusted local engineering use

    from pathlib import Path

    result = studio.align_final_speech(
        artifact_id="voice_<actual_converted_artifact_id>",
        transcript="Hello Zoe",
        dictionary=Path("/trusted/models/english.dict"),
        acoustic_model=Path("/trusted/models/english_acoustic.zip"),
        executable="mfa",
    )

Use an actual artifact ID returned by Studio.convert or
Studio.synthesize_selected, and supply the exact transcript that was spoken.
Do not copy the example ID or model paths literally. Studio requires a
valid local conversion provenance sidecar; its unsigned hash proves consistency,
**not authenticity, speaker identity or consent**.

The adapter runs 'mfa --version', then the MFA 'align' CLI on a private,
temporary corpus, parses the output TextGrid and validates phoneme intervals
against the exact final WAV SHA-256 and transcript SHA-256. No shell command
interpolation is used; intermediate files are deleted after the run.

## What the result means

- The alignment segments' confidence is **null** because MFA's TextGrid does
  not provide per-phone confidence scores. No artificial score of 1.0 is added.
- The mouth-intent planner deliberately maps unknown-confidence intervals to
  neutral/rest until there is separate, verified quality evidence.
- 'rig_activation_allowed' is always **false**. The 14 semantic mouth intents
  are **not** 14 painted Live2D shapes; Zoe's 'ParamMouthOpenY' and
  'ParamMouthForm' remain gated pending geometry and deformation review.
- Phoneme timings may still be wrong even when MFA succeeds. The operator
  must check transcription, language/dictionary fit, voice intelligibility,
  phoneme coverage and timing against the actual final audio.
- There is no verified end-to-end MFA run in the current environment. CI
  execution and real model quality remain separate blockers.

## Tests

Run: python3 -m unittest discover -s tests -p 'test_zoevoicegen_studio*.py' -v

The MFA adapter tests exercise parsing, safety bounds and the subprocess
contract using a synthetic mock MFA executable. The MFA service tests cover
the conversion-provenance gate and downstream neutral intents with a mocked
alignment result. These tests do **not** demonstrate successful forced
alignment on real speech.
