# RC91 — media-clock mouth cues

The existing voice-output controller exposes an opt-in trusted
browser API:
    ZoeVoiceOutput.speakServerOnly(utterance, {mouthEnvelope:true})
It requests RC90 mouth_envelope metadata on the existing TTS request.
Ordinary speech retains its existing behaviour and requests no
envelope. No browser fallback is used by this opt-in API.

The envelope must match schema v1, rms_mouth_open, 40 ms frames,
duration <= 60 seconds, exact frame count and finite levels in [0,1].
The artifact ID must match the existing same-origin audio URL and
media duration must agree within 40 ms. Invalid/unavailable metadata
does not interrupt audio. During confirmed playback, a 33 ms polling
timer samples currentTime, linearly interpolates between frame
centres, and fades to closed over the final 20 ms. The timer never
advances a second speech clock. It emits zoevoice:mouth events with
artifact_id, opening and active. Waiting, pause, seeking, completion,
error, replacement and cancellation stop the timer and reset to
opening=0, active=false if cues were active. A stale callback cannot
restart a retired cue sequence. Resume requires a playing event.

No renderer subscribes in this revision. No facial authoring,
blink, eyelash, texture, rig or default voice selection changes.
This is audio amplitude, not phoneme-specific lip-sync. Media time
and event tests simulate browser APIs; actual audio-device timing,
background throttling, renderer deformation and complete application
execution remain unverified. Server-only is not itself proof that
the configured backend is local or free.

Local Node v22.16.0:
    node --check zoeos_ui/web/voice-output.js
    node --test tests/zoespeech_voice_output.test.js
18/18 passed (12 previous, six new), 138.39401 ms. The two original
files matched their repository blobs before patching, and both
tested output blobs match the committed versions:
- d4249b09adeaa51f73ac978b7b9c6eaf632003c5
- 9b5d8e44e173b920a4e10b3e511b3fd1b8390bf8
Existing runtime CI already includes the amended test file.
No paid service, new dependency, production activation or merge.
Next: connect a verified canonical rig renderer through the
existing mouth-only parameter gate, with independent blink/lash
preservation and real audio/visual acceptance tests.
