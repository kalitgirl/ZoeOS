# ZoeSpeech v0.9.8 temporal CNN candidate

Executed local CPU training on 914 synthetic stream speech segments, including 144 positives, using PyTorch and eSpeak. Architecture: 13 MFCC/energy channels × 29 ordered time positions, two valid temporal convolution layers (16 and 24 filters, kernel 1×5), a 16-unit ReLU dense layer, sigmoid output. Training-only dropout and balanced sampling. Threshold 0.395 selected on development only by minimising missed events plus false triggers. Same segment extractor as earlier model; all comparisons exclude mandatory Whisper confirmation.

| Split (36 positive events each) | Baseline TP / false triggers | Prior MLP TP / false triggers | Temporal TP / false triggers |
|---|---:|---:|---:|
| Development (363.461 s) | 26 / 11 | 20 / 6 | 31 / 12 |
| Previously evaluated regression (357.648 s) | 30 / 12 | 23 / 9 | 24 / 7 |
| Fresh synthetic presets (359.714 s) | 32 / 14 | 22 / 9 | 34 / 12 |

Fresh test recall 94.4%, versus 88.9% baseline, but regression recall falls from 83.3% to 66.7%. Across both evaluation streams, baseline 62/72 true events and 26 false triggers; temporal 58/72 and 19 false triggers. **Retain current runtime model.** This candidate is not ready for always-on use; false triggers remain high. Median new-test end-relative delay 268.3 ms excludes microphone and transport latency.

Exported actual trained weights to FP32 ONNX IR 8/opset 13, input [1,13,1,29], output [1,1]. Input is the first 377 elements of the existing MFCC vector reshaped channel-major; not a drop-in replacement for the 385-feature model or openWakeWord. Channel normalisation folded into first valid convolution. OpenCV DNN 4.13.0 tested 687 evaluation feature vectors against original PyTorch inference: zero decision changes, maximum absolute score error 8.344650268554688e-7. File 45,133 bytes, SHA256 71f1f09539252e97f4cdd799cc4034e27dcc79db39d71a97652264e54b6969f6. Official ONNX Runtime/checker unavailable. Candidate ZIP delivered separately with training and export scripts, weights, evaluation and parity fixture. No runtime changes or paid APIs.

Limitations: synthetic eSpeak presets are not independent human speakers; no real microphone, room echo or overlapping speech. New test uses distinct presets and seed; regression is not untouched. Current PR CI reported nine failed workflows on previous head. Next: real consented positive and hard-negative corpus and long-form evaluation, then improve segmentation and verify ONNX Runtime and end-to-end confirmation before promotion.
