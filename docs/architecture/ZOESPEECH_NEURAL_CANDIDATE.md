# ZoeSpeech v0.9.7 neural candidate

An offline stream-trained MLP (385 MFCC-derived features, 24 ReLU units, sigmoid) was trained on 455 detected synthetic audio segments (72 positives). Training, development and test use distinct eSpeak presets. Threshold 0.225 selected on development by minimising missed wake events plus false activations, with false activations as tie-breaker.

| Split | Wake events | Baseline TP | Baseline false triggers | MLP TP | MLP false triggers |
|---|---:|---:|---:|---:|---:|
| Development | 36 | 26 | 11 | 20 | 6 |
| New test, 357.648 seconds | 36 | 30 | 12 | 23 | 9 |

Test recall falls from 83.3% to 63.9%; false triggers fall 25%. Combined error count increases from 18 to 22. Reject as runtime replacement; preserve existing mandatory Whisper confirmation. Test audio uses synthetic voices only, not independent humans or actual room/microphone conditions. The baseline comparison uses identical endpoint segments, without the deployed confirmation gate, and is not a full system accuracy claim.

The candidate was also exported as FP32 ONNX IR 8/opset 13 with input [1,385] and output [1,1]. OpenCV DNN 4.13.0 executed 640 parity inputs (540 synthetic audio-derived and 100 numeric vectors); zero decision changes and maximum score error 6.511208592296924e-7. Model is 37,496 bytes, SHA256 cd17e72261d7b405599566a06f908b82a638e699eade15d09fd3c31cc3beb764. Official ONNX Runtime validation remains outstanding. Candidate bundle contains training and export scripts, weights and JSON reports. No candidate weight or threshold activated.

Next: collect consented real utterances and long-form negative audio, improve endpointing and train with temporal context; assess held-out recall and false alarms per hour before runtime promotion.
