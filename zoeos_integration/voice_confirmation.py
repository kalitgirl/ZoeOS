"""Trusted single-window confirmation; never submits dialogue or writes memory."""
from .zoespeech_turn_state import State
from .voice_turn_transcription import _require_listening, listen_window
from . import transcription


def clear_stale(runtime):
    """Caller holds runtime lock; discard text when the listening turn ends."""
    pending = getattr(runtime, '_voice_confirmation', None)
    turn = runtime.conversation_turn
    if pending is not None and (turn.state is not State.LISTENING or pending[0] != turn.generation):
        runtime._voice_confirmation = None


def stage(runtime, generation, audio, *, owner_authorized=False):
    """Stage one complete window for manual review, replacing any earlier stage."""
    if owner_authorized is not True:
        raise transcription.TranscriptionError('owner_session_required', 401)
    with runtime._lock:
        _require_listening(runtime, generation)
        token = object()
        runtime._voice_confirmation = (generation, token, None, None)
    try:
        result = listen_window(runtime, generation, audio, owner_authorized=True)
        with runtime._lock:
            _require_listening(runtime, generation)
            pending = getattr(runtime, '_voice_confirmation', None)
            if pending is None or pending[1] is not token:
                raise transcription.TranscriptionError('stale_voice_confirmation', 409)
            text = result.get('text')
            if (result.get('ok') is not True or result.get('provider') != 'zoespeech_local'
                    or not isinstance(text, str) or not 0 < len(text.strip()) <= 4000
                    or text.strip().startswith('/')):
                raise transcription.TranscriptionError('invalid_voice_confirmation', 422)
            runtime._voice_confirmation = (generation, token, result, text.strip())
            return result
    except BaseException:
        with runtime._lock:
            pending = getattr(runtime, '_voice_confirmation', None)
            if pending is not None and pending[1] is token:
                runtime._voice_confirmation = None
        raise


def confirm(runtime, generation, receipt, reviewed_text, *, owner_authorized=False,
            capture_complete=False):
    """Consume exact staged result once and enter CONFIRMING, not THINKING."""
    if owner_authorized is not True or capture_complete is not True:
        return None
    from .voice_turn_lifecycle import advance
    with runtime._lock:
        clear_stale(runtime)
        pending = getattr(runtime, '_voice_confirmation', None)
        turn = runtime.conversation_turn
        if (type(generation) is not int or generation != turn.generation
                or turn.state is not State.LISTENING or pending is None
                or pending[0] != generation or receipt is None or pending[2] is not receipt
                or type(reviewed_text) is not str or reviewed_text != pending[3]):
            return None
        runtime._voice_confirmation = None
        if not advance(runtime, generation, State.CONFIRMING, owner_authorized=True):
            return None
        return reviewed_text
