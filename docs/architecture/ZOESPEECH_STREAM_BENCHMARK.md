# ZoeSpeech v0.9.4 — simulated continuous-stream benchmark

Executed locally on 24 November 2026, with the unchanged v0.9.3 MFCC classifier. A 20 ms energy endpoint detector uses 40 ms onset, 260 ms end silence, short pre-roll and a three-second candidate limit. Synthetic continuous streams include varied eSpeak presets, separated near-miss utterances, additive noise and impulses. Development and held-out test use different presets. Threshold selected on development only.

| Split | Duration (s) | Positive events | Original TP | Original false triggers | Tuned TP | Tuned false triggers |
|---|---:|---:|---:|---:|---:|---:|
| Development | 360.814 | 36 | 34 | 12 | 32 | 6 |
| Test | 353.649 | 36 | 23 | 6 | 18 | 6 |

Original threshold 0.345; development-selected threshold 0.945. Held-out recall declined from 63.9% to 50%, with unchanged false triggers. **Reject the tuned threshold. Neither setting is suitable for always-on deployment.** Held-out original false triggers extrapolate to approximately 61 per simulated hour, not a measured field rate. Median end-relative detection delay for original threshold was 266 ms; p95 276 ms. This excludes microphone and transport delay. The offline synthetic test does not establish real-device accuracy or speaker generalisation; no overlapping speakers or room echo were tested.

The reproducible benchmark source, unchanged baseline weights and full results are distributed in the v0.9.4 candidate bundle. No model or threshold change is activated in ZoeOS. Next: train on streaming context and hard negatives, retain independent evaluation presets and acquire consented real-speech data. Prior openWakeWord/ONNX dependency and CI validation blockers remain.
