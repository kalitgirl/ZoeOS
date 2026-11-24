# ZoeSpeech RC20 — confirmed vocabulary memory

Owner-only local commands:
- /vocab confirm TERM
- /vocab list
- /vocab pin TERM CONFIRM
- /vocab forget TERM CONFIRM

Enable ZOEOS_CONVERSATION_MEMORY=1 to use the commands. Terms begin
as 30-day candidates. Three explicit confirmations across at least
two days, spaced by at least ten minutes, qualify for 180-day long-term
retention. Only explicit pinning grants permanent retention. Repeated
transcription, model output and ordinary dialogue do not reinforce
terms. Up to 32 entries, with six ranked long-term or pinned entries
eligible per prompt. Case-insensitive matching, restricted ASCII
spelling, 40 characters/four words per entry and rejection of common
send/wake/credential terms. The filter is heuristic, not a complete
secret detector. No terms are automatically seeded. Expiry pruning and
write rollback use the existing private memory store. Memory clear
also clears vocabulary. Forgetting a term does not delete other
occurrences in conversation history or host environment settings.

To use learned terms in recognition, set all three host options:
- ZOEOS_CONVERSATION_MEMORY=1
- ZOEOS_SPEECH_VOCABULARY=1
- ZOEOS_SPEECH_LEARNED_VOCABULARY=1

The owner-authorized local WAV route takes a snapshot of eligible terms
for an explicitly vocabulary-requested window. Decoder policy validates
terms again, deduplicates against the host glossary and requires the
additional opt-in. No raw history is forwarded. RC19 manual review,
no automatic voice submission and no prosody context remain in force
for vocabulary-enabled browser turns. Wake recognition and ONNX are
unchanged. In-flight requests may already have received an older
glossary when a term is forgotten. This is spelling vocabulary bias,
not pronunciation learning, acoustic model training or proof of better
recognition.

## Local validation

Executed in /mnt/data/zoe_rc20 using the staged RC19 subset:
149 Python tests and 45 Node tests passed, 194 total, zero failures
or skips. Includes nine new vocabulary policy cases and six real
Memory/decoder-option integration cases. Verified exact Git blobs:
- vocabulary_memory.py: 1cc8254b69b9e9cd75041e643703f9222da9e15e
- conversation_memory.py: 86fc3337465dbf5786a565e019ebd40dc12450a8
- chat_lifecycle.py: cdfa52f5147a6a9a3c653165d0e1ec6ef0626999
- zoespeech_vocabulary.py: 30a11a54563bad65f903dc4c43384d5b72a60b28
- test_vocabulary_memory.py: ae5a32cfe5457e6230874aa50dd3f8daa4d5d96c
- test_vocabulary_integration.py: 2e604f5a8b117c125a7cddd02b916f85007393ca

Commands:
python -m unittest discover -s tests -p 'test_*.py'
node --test tests/*.test.js

Staged suite is not a full checkout; earlier mocks/synthetic audio
remain. Tests do not exercise the modified HTTP route, runtime command
routing, browser, or loaded Whisper checkpoint. No paid API or new
dependency, deployment or merge. Full CI and recognition accuracy
remain release blockers.
