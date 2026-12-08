# RC77 — realtime speech paid-provider permission

The local file transcription route already defaults to local and
requires ZOEOS_ALLOW_PAID_SPEECH=1 before cloud requests. The realtime
WebSocket bridge previously defaulted to cloud in its requested()
predicate and did not check that paid permission. RC77 aligns it:
local is the default; explicit cloud provider, both cloud feature
flags, exact paid permission 1, credentials and websocket availability
are required before start. Existing append/commit configuration checks
also inherit the new gate. Poll closes a still-open session if its
configuration is no longer enabled; cancel remains available.
No automatic fallback or cloud call is added.

Six focused offline tests passed locally in 0.006s, using the complete
changed realtime module and a minimal transcription dependency
containing the exact TranscriptionError class; mock WebSocket only.
The original copied module matched a0ecf765bc6ea6aaa7d13ee5208d3dd2d3e6f19c.
Tested and committed blobs match:
- 09b9a9602efd7b7ae348c79d9e12488aa4a63625
- c5c147733c1fa3d0a5b2a7af532468bc6ccd7103
Tests cover default-local, exact permission, missing flags and key,
append/commit rejection after removal, poll cleanup and cancel.
No real provider call, full application test, hosted CI, actual
Whisper inference or deployment. No guarantee of instantaneous
revocation while an already-authorized network operation is in flight
or when no client operation occurs; existing session expiry remains.
No paid compute manually initiated or merge. No desktop execution
device was connected at inspection.
