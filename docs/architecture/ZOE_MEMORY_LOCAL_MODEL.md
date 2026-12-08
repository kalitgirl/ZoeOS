# Local semantic memory candidate

Use Xenova/all-MiniLM-L6-v2, Apache-2.0, pinned revision cb3d680149bf9a3209564e1b27ab3bb355b65707. Quantized ONNX weights approximately 23 MB, 384 hidden dimensions. Candidate only; compatibility and latency not yet measured.

Explicit manual provisioning (no automatic downloads):
```sh
mkdir -p "$HOME/.local/share/zoeos/models/embeddings"
cd "$HOME/.local/share/zoeos/models/embeddings"
curl --fail --location -o model.onnx https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/cb3d680149bf9a3209564e1b27ab3bb355b65707/onnx/model_quantized.onnx
echo 'afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1  model.onnx' | shasum -a 256 -c -
curl --fail --location -o tokenizer.json https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/cb3d680149bf9a3209564e1b27ab3bb355b65707/tokenizer.json
```

Stop if checksum fails. Tokenizer is revision-pinned but its checksum has not been independently verified. Install compatible onnxruntime, tokenizers and numpy in an isolated Python environment. Intel macOS wheel availability depends on Python and OS versions.

Enable ZOEOS_CONVERSATION_MEMORY=1, ZOEOS_UNIFIED_MEMORY=1, and ZOEOS_MEMORY_ONNX_DIR pointing to the directory only after successful verification. Local semantic search does not ensure that the conversational transport is local.

Acceptance: real CPU inference, finite unit-normalised 384-dimensional embeddings, paraphrase ranking above unrelated text, cold and warm latency and peak RAM measurements. No paid service required. No model files bundled.
