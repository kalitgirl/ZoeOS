# ZoeSpeech v0.9.5 — MFCC ONNX conversion

The experimental MFCC classifier from v0.9.3/v0.9.4 has been exported as hey_zoe_mfcc.onnx (1,847 bytes), ONNX IR 8 / opset 13, float32 Gemm + Sigmoid. Input features [1,385], output score [1,1], external threshold 0.345. Original learned weights preserved to float32 precision. No retraining or paid APIs.

Actual verification in OpenCV DNN 4.13.0: 797 inputs (540 synthetic audio-derived feature vectors and 257 synthetic numerical vectors), zero classification changes versus original float64 NumPy inference, max absolute score error 4.229522924115159e-7, mean 1.2517691073715265e-8. SHA256 2ae7d9343c80fdc68ac9de337c57068ba2d7c36ec5a379fae8fce7573ad7c4ae. Official ONNX checker and ONNX Runtime unavailable in export environment.

Delivered separately in ZoeSpeech_v0.9.5_ONNX.zip with original weights, reproducible export, feature extraction and parity test. Not installed or activated. This classifier is NOT interchangeable with openWakeWord's [1,16,96] embedding input. It needs an MFCC-specific runtime adapter and external speech segmentation. Conversion parity is not recognition accuracy; earlier continuous-stream results remain insufficient for deployment.
