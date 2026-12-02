# RC85 — optional local GGUF cognitive transport

Introduces LocalGGUFTransport as an explicit host-constructed instance
of the existing CognitiveTransport contract. Uses the documented
llama-cpp-python Llama(model_path=...) and create_chat_completion APIs:
https://llama-cpp-python.readthedocs.io/en/stable/

Requires an existing local .gguf, an externally trusted SHA-256 and
explicit chat format. CPU only, default context 4096 and output 256
tokens. Checks the file magic, digest and filesystem identity at load,
and detects changed stat identity on subsequent requests. No model
download, remote API, automatic provider fallback or tool execution.
The host must keep the model on a trusted filesystem with no concurrent
writers; stat/hash checks do not establish race-proof immutability or
native model safety. Serial nonblocking admission, bounded text input
and output, and rejection of incomplete or tool-bearing responses.
A generation failure clears cached model references. Context overflow
can still be rejected by the backend; character limits are not token
counts. No hard native inference timeout or guaranteed memory release.

Local Python 3.13.5: python -m unittest discover -s tests -v
8/8 passed in 0.012s. Real temporary file/digest operations, mocked
llama_cpp.Llama and a minimal CognitiveReply/CognitiveTransport stub.
Exact tested Git blobs:
- dffe322aef88da8d376bdce35f21609306d3c976
- b0ce6e8a955f8d0c24f238af1477d30105d5fd5e
No llama_cpp, transformers, onnxruntime or whisper was installed in the
local environment; no GGUF weights found in inspected directories and
no ollama or llama-cli on PATH. No genuine model execution.

Default-branch search found existing ZoeCode GGUF benchmark profiles;
reuse their provisioning knowledge rather than downloading another
model blindly. RC85 does not modify default_transport or the RC84
voice allowlist, and the actual cognitive-session gate still needs
integration tests. Optional llama-cpp-python is not a new mandatory
dependency. No paid provider call, activation, full application test,
hosted CI pass or merge. Next: verify a trusted local host model and
integrate explicit local-only selection and owner-opted-in recall.
