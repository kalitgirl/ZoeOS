# RC73 — optional reference scoring for first genuine Whisper smoke

The existing RC58 independent smoke counts decoded words, but cannot
distinguish correct words from an equally long incorrect transcription.
RC73 adds an opt-in reference score using the existing RC54 normalization
and word edit distance. The RC70/71 paired runner accepts --score-reference
on either backend and supplies the pinned RC69 synthetic speech reference
only to the parent smoke command, not the model worker. Reports expose
reference word count, word errors and word error rate, not decoded text.
Silence remains a separate unwanted-word-count control; WER is undefined
for an empty reference. The default unscored schema is unchanged.

From the repository root with verified local assets and the extracted
RC69 WAV directory:

    python -m modules.ZoeVoiceGen.whisper_smoke_pair /path/to/fixtures native --checkpoint /local/tiny.en.pt --checkpoint-sha256 d3dd57d32accea0b295c96e26691aa14d8822fac7d9d27d5dc00b4ca2826dd03 --whisper-version VERSION --score-reference

The ONNX subcommand accepts the same scoring flag, with its existing
manifest arguments. Replace placeholders with reviewed actual values.
A single synthetic reference score is not representative ASR quality,
so quality_measured and production_ready remain false.

Local focused tests: 13/13 passed in 0.010s (seven prior report tests,
six new reference tests). The actual smoke and pair modules were copied
and updated; the fixture uses the inspected benchmark's exact _tokens
and _distance function bodies in a minimal dependency module, not a
complete repository checkout. Recognizer outputs are mocked. Original
RC69 input verification returned exit 0 for both actual WAV files.
Local tested source/test blob hashes:
- 624fbd5ba97bb0b1d5f8f88fa38f935abcfb7f0e
- 14a77a7bbeffd59fbf71b86afb4d442cc8850798
- 8535e3ebfab00e937ed8367e655006a1d1474273
- 61fec38c53c9d556309578ec768f7c543ccb3485
All match committed files. No full-suite or successful CLI-to-model
execution or real recognition accuracy claimed.

Actual environment checks: Python 3.13.5, torch and NumPy present;
Whisper, ONNX Runtime, Transformers, Optimum, faster-whisper and Vosk
absent. DNS resolution failed for package/model hosts and alternate
PyPI JSON retrieval failed. Standard model cache paths absent and no
connected desktop device. No paid compute, installation, live routing,
deployment or merge. Next: execute the existing scored smoke on a
provisioned trusted host; do not substitute further simulated scores.
