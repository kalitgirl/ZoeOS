# ZoeSpeech v0.9.3: offline MFCC baseline benchmark

A separate experimental classifier was trained on 24 November 2026 in a local Python environment using NumPy, SciPy, scikit-learn and eSpeak. This does not replace the planned openWakeWord ONNX model or enable any new runtime path.

- Input: 16 kHz mono audio, known clip boundaries.
- Features: 12 MFCCs plus relative energy sampled at 29 time positions, duration, seven MFCC standard deviations (385 features).
- Classifier: balanced regularised logistic regression, C=0.1. StandardScaler folded into plain numerical weights.
- Training: 1,876 feature rows, including 124 positive rows; original synthetic corpus plus extra near-miss examples and synthetic noise.
- Development: 128 base synthetic utterances, each with clean and noisy variant. Threshold 0.345 selected on development only.
- Held-out synthetic preset test: 192 base utterances, 384 correlated clean/noisy clips. Presets en-uk-wmids, en-sc+m3, en-us+f5.

| Split | TP | FN | FP | TN |
|---|---:|---:|---:|---:|
| Development | 16 | 0 | 0 | 240 |
| Test | 24 | 0 | 11 | 349 |
| Test clean | 12 | 0 | 5 | 175 |
| Test synthetic noise | 12 | 0 | 6 | 174 |

Test recall 24/24; negative clip false activation fraction 11/360 = 3.06%. This is not a human speaker generalisation result, microphone measurement, streaming false alarms per hour, or production accuracy. All audio is synthetic eSpeak, with held-out presets rather than independent human speakers. The strict baseline treats "Hi Zoe" and longer phrases as negatives. Exported numerical weights were checked for finite values and shape (385,); the NPZ, training source and JSON report were delivered separately as a downloadable candidate bundle. No weights are installed or activated in ZoeOS.

The openWakeWord/ONNX feature dependencies remain unavailable in the execution environment. Next: obtain trusted frontend weights and compatible dependencies, collect consented human evaluation audio, and measure continuous-stream false alarms and activation latency before any deployment.
