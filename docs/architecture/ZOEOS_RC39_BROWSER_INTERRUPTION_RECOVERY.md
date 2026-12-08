# RC39 — browser acoustic interruption resource recovery

The existing optional local acoustic barge-in monitor now has a
15-second startup watchdog covering AudioContext resume, microphone
permission and worklet loading. A timeout stops the monitor, releases
resources already obtained, and reports failure once through the existing
application callback. If the browser later returns a microphone stream
after cancellation, the cancelled startup disposes it and rejects.
The browser's permission prompt itself cannot be forcibly dismissed,
and the startup promise may remain pending until the browser settles it.

Cleanup detaches handlers, independently attempts to stop each track
and disconnect nodes, closes the audio context on a best-effort basis,
and clears timers. Repeated cancellation does not release the same
resources twice. Late callbacks are guarded. A successful startup
replaces the startup watchdog with the existing 60-second monitor
lifetime. No changes to energy thresholds, echo-cancellation requirement,
voice-send confirmation, default opt-in, server providers or audio uploads.
The existing application failure callback disables acoustic interruption;
manual microphone control remains available.

## Fresh local verification

Copied the focused RC38 fixture to /mnt/data/zoe_rc39.
Executed:
    node --check zoeos_ui/web/zoespeech-barge-in.js
    node --test tests/zoespeech_barge_resources.test.js
    python -m unittest discover -s tests -q

All ten new JavaScript resource tests and all 40 existing focused Python
tests passed (50 total). JavaScript tests execute the actual browser
module in Node VM with simulated Web Audio, media streams, timers,
permission promises and synthetic sample blocks. No real microphone,
browser hardware, acoustic accuracy or provider cancellation is measured.
The exact tested and committed blobs are:
- zoespeech-barge-in.js: 9cd68de55534030dbf9afd38fc156b6f4bbe82e0
- zoespeech_barge_resources.test.js: 881aa2a5aa78829d3edc121530b0c0c671f5a60a

This repair is in the actual browser source, not a new server-side
voice lifecycle integration. RC38 host lifecycle wrappers remain
unconnected to the inspected server/browser flow. No new dependencies,
paid calls, merge, deployment or release approval.
