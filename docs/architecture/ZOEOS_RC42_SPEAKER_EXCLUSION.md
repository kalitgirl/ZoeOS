# RC42 — optional contrastive local speaker matching

The existing optional Resemblyzer-based ZoeSpeech reference filter
now accepts an additional owner-provisioned exclusion reference,
intended for Zoe's generated voice. It uses the same locally configured
CPU encoder for both references and the candidate. A candidate must
meet the existing target similarity threshold and, if exclusion is
requested, its target cosine minus exclusion cosine must meet the
configured minimum margin. Rejections use the existing
speaker_not_matched error; the filter is never authentication.

Configuration (trusted host environment, local authorised WAVs only):
- ZOEOS_SPEAKER_FILTER=1
- ZOEOS_SPEAKER_REFERENCE=/private/owner.wav
- ZOEOS_SPEAKER_WEIGHTS=/private/trusted-encoder-weights.pt
- ZOEOS_SPEAKER_THRESHOLD=0.80 (existing default)
- ZOEOS_SPEAKER_EXCLUSION_REFERENCE=/private/zoe-generated.wav (optional)
- ZOEOS_SPEAKER_EXCLUSION_MARGIN=0.10 (default; allowed 0.05–0.50)

Use distinct authorised mono 16 kHz PCM16 reference WAVs, 5–30 seconds,
with at least three seconds of preprocessed speech. Existing local
weights and Resemblyzer installation are required. No automatic download.
An explicitly requested missing exclusion file or invalid margin makes
configuration unavailable. Identical raw reference samples, invalid
embeddings and failed enrollment reject inference. Both reference
content digests contribute to the existing in-process cache key;
removal/change of the exclusion reference rebuilds the cache.
Reference embeddings remain process-local; no new persistent template
store, scores in API responses, or audio uploads. Do not commit private
reference WAVs or model weights. Restart the process to remove cached
reference embeddings when disabling the filter.

Existing single-reference and disabled modes remain available. The
threshold and margin are uncalibrated engineering defaults, not
probabilities or verified accuracy. A synthetic voice derived from the
owner may be too similar for reliable differentiation. This filter
does not separate overlapping speakers, identify unknown speakers,
classify background music, or prove echo cancellation. It applies
to the existing local transcription matching path, not the browser
acoustic interruption monitor or cloud transcription. No new model
weights, backend installation, permission or paid request.

## Executed validation

Copied the RC41 focused fixture to /mnt/data/zoe_rc42 and added
the actual updated speaker module and ten new tests. Executed:
    python -m unittest discover -s tests -q
    node --test tests/*.test.js

50 Python and 35 JavaScript tests passed (85 total). The new tests
use actual temporary WAV files and NumPy with a mocked Resemblyzer
encoder and predetermined embeddings. Tests cover clear/ambiguous
matching, exclusion rejection, legacy and disabled modes, invalid
configuration, identical references, cache refresh and invalid
embeddings. Real speech, speaker accuracy, live audio, full existing
speaker integration tests and complete repository CI were not run
in this selected fixture.

Exact tested and committed Git blobs:
- zoespeech_speaker.py: 22755492ae6f989657ba0df2cf7f7b4e44315b6b
- test_speaker_exclusion.py: c3e58a54216f306308f09d9305928aa700475a57

No new external dependency, paid calls, merge, deployment or release
approval. Real-device threshold calibration and independent held-out
owner/Zoe/other-speaker/echo evaluation remain required.
