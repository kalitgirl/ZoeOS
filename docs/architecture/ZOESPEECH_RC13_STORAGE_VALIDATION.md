# ZoeSpeech RC13 — memory startup and storage hardening

Inspected PR #422 at b6219009c7938e35fa402c5fb717cd93f9c32aa9.
All ten workflows reported failure. Runtime validation, cognitive offline
validation and character continuity failed jobs returned empty step
summaries. No evidence connects those CI failures to the defect below.

Local reproduction against the prior hash-matched memory module:
non-object JSON caused AttributeError; incomplete turn/fact records
caused KeyError at startup. RC13 validates the core persisted schema,
record identifiers, duplicate JSON keys, record bounds, retention values,
salience scores and objective graph before pruning. Nonfinite constants,
excessive numbers/nesting and nonregular files are rejected. Invalid
core state remains untouched; startup fails closed, rather than silently
discarding history or opening an unauthenticated fallback. Legacy
optional salience/last_counted fields remain compatible. Style and mode
retain their existing separate handling.

The existing 8 MB cap now applies to serialized writes as well as
bounded reads. Oversized writes fail before replacing the file; existing
RC12 mutation rollback preserves live state. The cap is an engineering
choice, not a new retention tier. No automatic repair, encryption,
multi-process locking or authenticated storage is introduced.

## Executed local tests

113 Python unittest cases and 17 Node tests passed in the staged RC12
source subset plus nine new storage validation cases (130 total).
Zero failures in the final run. Commands:
- python -m unittest discover -s tests -p 'test_*.py'
- node --test tests/zoespeech_conversation.test.js tests/zoespeech_voice_output.test.js

Exact local Git blob hashes match the committed changes:
- zoeos_integration/conversation_memory.py: 3a6cad7793b330f3d1091257efc076cd3b9f6877
- tests/test_memory_storage_validation.py: 3b051dbbdc121f568ef6781430fb30f37578ac76

The selected test subset retains the previously documented mocks,
synthetic audio and strategy validator fixture. This is not a full
checkout, real microphone/voice integration, native macOS validation
or successful CI. Full application startup with corrupt memory is not
tested, only the actual Memory initializer. CI root cause remains
unknown. No new paid API, dependency, merge or deployment.
