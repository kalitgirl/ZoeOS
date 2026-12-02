"""Opt-in no-network cognitive response for a confirmed voice turn."""
from .zoespeech_turn_state import State
from .voice_turn_lifecycle import advance, cancel, claim_confirmed


def respond(runtime, generation, *, owner_authorized=False):
    """Bind one local reply; never store it or execute a skill here."""
    if owner_authorized is not True:
        return None
    with runtime._lock:
        session = runtime.cognitive_session
        if session is None:
            return None
        text = claim_confirmed(runtime, generation, owner_authorized=True)
        if text is None:
            return None
        token = object()
        runtime._voice_reply = (generation, token, None, False)

    def current():
        turn = runtime.conversation_turn
        slot = getattr(runtime, '_voice_reply', None)
        return (turn.generation == generation and turn.state is State.THINKING
                and slot is not None and slot[1] is token)

    try:
        reply = session.respond(text, local_voice_only=True)
        with runtime._lock:
            if not current():
                return None
            message = reply.message
            if (reply.ok is not True or reply.skill_id is not None
                    or reply.provider not in {'local_identity', 'local_avatar_command', 'local_fallback'}
                    or not isinstance(message, str) or not 0 < len(message.strip()) <= 12000):
                cancel(runtime, owner_authorized=True)
                return None
            message = message.strip()
            eligible = reply.provider != 'local_fallback'
            runtime._voice_reply = (generation, token, message, eligible)
            if not advance(runtime, generation, State.SPEAKING, owner_authorized=True):
                if current():
                    cancel(runtime, owner_authorized=True)
                return None
            return {'generation': generation, 'user_text': text, 'assistant_text': message,
                    'provider': reply.provider, 'memory_eligible': eligible}
    except BaseException:
        with runtime._lock:
            if current():
                cancel(runtime, owner_authorized=True)
        raise
