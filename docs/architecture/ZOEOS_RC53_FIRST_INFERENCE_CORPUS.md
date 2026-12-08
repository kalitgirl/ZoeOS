# RC53 — first-inference corpus and external execution blocker

Reviewed draft PR #422 at e05faf10d446f529de46255f57d72d3ddcc8cf63.
All 14 returned PR-triggered hosted workflows still failed. Local
Python 3.13.5 has NumPy, huggingface_hub and torch; voxlock, onnxruntime
and onnx remain absent. DNS lookups for huggingface.co and pypi.org
failed. Pinned model file/tree requests were inaccessible. No genuine
model files or independently trusted asset digests obtained.

Rechecked the RC52 host kit: all ten source/test checksums matched;
50 selected contract tests passed in 0.333 seconds. No complete
repository or actual model test claimed.

Prepared a separate portable synthetic audio evaluation ZIP using
local eSpeak, ffmpeg and NumPy. Eight aligned mono 16 kHz PCM16 WAV
pairs: two competing synthetic speech, two tonal interference (music
proxy), two seeded noise, two target-absent controls. A distinct
synthetic enrollment clip is 10.3044375 seconds; total mixture
duration 31.3285 seconds. The archive includes the RC45-compatible
manifest, intended transcripts, generator and runbook. All 19
corpus file SHA-256 checks passed and ZIP integrity passed. Inputs
were checked for alignment, nonzero mixtures, target absence and
format. No human voice, model weights or private recordings included.
This is a diagnostic corpus with repeated synthetic speakers and
sentences, not independent held-out real-world quality evidence.
No extraction or WER benchmark performed.

Use this fixture with RC48 smoke, RC45 isolation_validation and RC50
stream benchmark on a trusted connected host with reviewed model
weights. Actual human owner-voice and real-device evaluation remain
necessary. No runtime changes or model promotion.

The desktop connector reports no connected devices. A connected Mac
or Linux host, or separately authorised capped remote compute, is
required for the next genuine inference attempt. Do not continue
adding mocked isolation capabilities as a substitute for inference.
No paid remote job was launched.
