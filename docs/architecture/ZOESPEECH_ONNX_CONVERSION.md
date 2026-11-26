# ZoeSpeech v0.9.5 — MFCC ONNX conversion

The experimental MFCC classifier from v0.9.3/v0.9.4 has been exported as hey_zoe_mfcc.onnx (1,847 bytes), ONNX IR 8 / opset 13, float32 Gemm + Sigmoid. Input features [1,385], output score [1,1], external threshold 0.345. Original learned weights preserved to float32 precision. No retraining or paid APIs.

Actual verification in OpenCV DNN 4.13.0: 797 inputs (540 synthetic audio-derived feature vectors and 257 synthetic numerical vectors), zero classification changes versus original float64 NumPy inference, max absolute score error 4.229522924115159e-7, mean 1.2517691073715265e-8. SHA256 2ae7d9343c80fdc68ac9de337c57068ba2d7c36ec5a379fae8fce7573ad7c4ae. Official ONNX checker and ONNX Runtime unavailable in export environment.

Delivered separately in ZoeSpeech_v0.9.5_ONNX.zip with original weights, reproducible export, feature extraction and parity test. Not installed or activated. This classifier is NOT interchangeable with openWakeWord's [1,16,96] embedding input. It needs an MFCC-specific runtime adapter and external speech segmentation. Conversion parity is not recognition accuracy; earlier continuous-stream results remain insufficient for deployment.


## v0.9.6 experimental runtime adapter

The existing owner-authorised keyword session endpoint now accepts a separate
MFCC ONNX backend, selected explicitly. It uses the original 385-feature
extractor, OpenCV DNN CPU inference, and SHA256-pinned v0.9.5 weights.
20 ms energy segmentation has bounded 100 ms history, 40 ms onset,
260 ms quiet endpoint, three-second maximum candidate and a one-second
cooldown after any candidate above the original 0.345 threshold.

Because v0.9.4 recorded unacceptable false activations, a candidate cannot
wake Zoe until local Whisper independently returns the standalone phrase
"Hey Zoe" (or "Hey Zoey"). No audio is uploaded or persisted by this
adapter. Existing optional speaker filtering applies to Whisper confirmation.
This is still experimental and cannot submit any command or grant permissions.
No measured improvement in false activations is claimed.

Provision the exact v0.9.5 hey_zoe_mfcc.onnx from the separate downloadable
bundle. Install optional CPU dependencies into the existing ZoeOS Python
environment. Keep normal local Whisper dependencies and checkpoint provisioned.

```sh
python -m pip install numpy scipy opencv-python-headless
export ZOEOS_TRANSCRIPTION_PROVIDER=local
export ZOEOS_WAKE_BACKEND=mfcc_onnx
export ZOEOS_WAKE_MODELS=/private/zoespeech/wake
```

Use the existing Z wake control. The default backend is unchanged; set
ZOEOS_WAKE_BACKEND=whisper to revert. Do not substitute the MFCC ONNX file
for the separate openWakeWord model. This backend is not always-on: it
uses the same foreground session bounds, no command pre-roll. Slow local
Whisper inference can exceed the client request timeout or cause missed wake
phrases. Test on headphones and real hardware before enabling.

Five isolated tests passed in the development container using NumPy,
SciPy and OpenCV 4.13.0, including actual ONNX loading, silence rejection
and mocked confirmation. Actual Whisper confirmation, full server/browser
integration, CI, and real-world wake accuracy remain unverified.

```sh
ZOEOS_TEST_MFCC_MODEL=/private/zoespeech/wake/hey_zoe_mfcc.onnx python -m unittest discover -s tests -p test_zoespeech_mfcc_wake.py
```
