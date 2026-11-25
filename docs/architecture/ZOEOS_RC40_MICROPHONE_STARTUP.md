# RC40 — bounded live microphone startup

The browser's shared startMicrophone entry point now owns a cancellable
startup controller before the transcription health request begins.
The health fetch and JSON response have an eight-second watchdog.
When the selected engine is local live, its setup has a separate
15-second watchdog; explicitly configured cloud live has 30 seconds.

On expiry the existing cancellation path invalidates the capture
generation before aborting, because a live engine may synchronously
emit its end callback. Conversation mode is paused rather than
automatically restarting. A successful phase clears its watchdog
without aborting the capture. Old timeout callbacks cannot abort a
subsequent phase. Manual cancellation and page hiding use the same
existing startup cancellation path. While a browser permission or
setup promise remains unsettled, the existing microphone-busy gate
remains held to avoid overlapping prompts. The deadline cannot force
the browser's permission UI to close or guarantee a provider has stopped.

The change is at the common browser call site, not inside each engine.
Legacy single-recording setup, native browser recognition behavior,
acoustic detection thresholds, voice-confirmation rules and provider
configuration are unchanged. The existing post-start microphone and
playback budgets remain unchanged. No measured latency reduction,
acoustic false-trigger improvement or full-duplex conversation is claimed.

## Executed local verification

Copied the RC39 focused fixture to /mnt/data/zoe_rc40.
Executed:
    node --check zoeos_ui/web/zoespeech-conversation.js
    node --test tests/*.test.js
    python -m unittest discover -s tests -q

60 tests passed (40 Python and 20 JavaScript), including ten new
watchdog tests for callback ordering, successful disarming, cancellation,
phase replacement, replay, invalid timeout bounds and incomplete
voice-send rejection. Exact tested and committed blobs:
- zoespeech-conversation.js: ddd765c1a2d02dbdf6ce7fe5c6ccf1a338b3d533
- zoespeech_startup_deadline.test.js: af669576a8a9a4085ecab5429b04f1a4288026b7

The app.js call-site update was inspected but not executed in the local
focused fixture. Tests use simulated timers, browser audio and provider
interfaces; full browser, live microphone and CI validation remain
outstanding. No new dependencies, paid calls, merge or deployment.
