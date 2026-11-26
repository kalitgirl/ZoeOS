# Zoe rig v12.93 Xcode development integration

The Library source Zoe_Rig_v12.93.html is preserved byte for byte (1,271,589 bytes; SHA-256 56b93e3a1a8124b69f0de50a6220b093da09461c651d797ae35f8b4043b79a30). Xcode includes it in Copy Bundle Resources. Rig Lab v12.93 is a toggleable inline development panel with a local, nonpersistent WebKit view and no production avatar replacement.

Verified on 26 November 2026: all eleven embedded JavaScript blocks passed node --check; original file Git blob f1f29ed34981785acac99666fb2583a14b4ec0ba matches the uploaded blob. No browser playback, Xcode build, native animation bridge or visual acceptance is claimed. Existing canonical avatar and recovery remain unchanged.

Before production promotion: validate blink eyelashes, left knee bend direction, foot orientation, hands and pinch contact; map runtime gesture and speech signals; verify resizing, hit testing and recovery; run native and browser CI. The separate experimental 3D model is not included.

Related updates remain independent pending validation: #414 contour rig, #418 motion/gaze, #424–426 facial artwork contracts, #422/#423 speech and ONNX, #420 voice, #421 personality, #419/#427 animation and audio overlap, #410 video validation. No automatic cloud opt-in or unvalidated merge.

## Opt-in live activity mirror
A native one-way link samples the existing local ZoeMotionRig state every 350 ms only while the Rig Lab toggle is enabled. The bundled adapter maps listening, thinking, speaking and idle; bounded mood names and wave/point/explain gestures. It uses the existing versioned engine and never takes over a manually started session. Paused or reduced-motion source stops the owned engine. No transcript, audio, credentials, actual pointer coordinates or arbitrary commands are transferred. Actual viseme, gait retargeting, gaze targets and production overlay replacement remain separate. Added five mock adapter checks to macOS CI; execution and native build remain pending.

## Facial activity and optional timed visemes
The native link now samples every 100 ms and refreshes the existing viewer-focus target at (350,180) while the production rig reports viewer attention. This is a scene-space attention cue, not actual eye tracking or pointer-coordinate mapping. The rig's original blink/lash implementation remains byte-identical. The existing audio output can expose a bounded, validated optional `viseme_cues` manifest (start/end in seconds, known rig viseme) tied to the active audio clock; the bridge only sends these cues when real playback is active. Missing or invalid cues do not generate synthetic phonemes. The current TTS API does not yet emit the manifest, so live phoneme playback remains unavailable until the producer and real clock are validated. Polling is not sample-accurate lip sync. Nine mock adapter checks cover this contract; native build and actual visual checks remain pending.
