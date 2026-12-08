"""Trusted generation-bound local transcription, with no turn or memory writes."""
from .zoespeech_turn_state import State
from . import transcription


def _require_listening(runtime, generation):
    turn = runtime.conversation_turn
    if (type(generation) is not int or generation != turn.generation
            or turn.state is not State.LISTENING):
        raise transcription.TranscriptionError('stale_voice_generation', 409)


def listen_window(runtime, generation, audio, *, owner_authorized=False,
                  vocabulary_context=False, learned_terms=()):
    """Return provisional recognition only for a still-current listening turn.

    The runtime lock is never held during inference. A result is not authority
    to advance, submit or retain a turn; consumers must recheck at commit.
    The caller still owns capture and actual inference cancellation.
    """
    if owner_authorized is not True:
        raise transcription.TranscriptionError('owner_session_required', 401)
    with runtime._lock:
        _require_listening(runtime, generation)
    try:
        result = transcription.transcribe_local_window(
            audio, vocabulary_context=vocabulary_context, learned_terms=learned_terms)
    except Exception:
        with runtime._lock:
            _require_listening(runtime, generation)
        raise
    with runtime._lock:
        _require_listening(runtime, generation)
        return {**result, 'turn_generation': generation, 'provisional': True}
