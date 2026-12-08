"""Serialize voice lifecycle and share admission with ordinary text chat."""
from .zoespeech_turn_state import State


def _sync_research(runtime):
    """Optional trusted research hook; never make live lifecycle depend on it."""
    handoff = getattr(runtime, '_research_asr_handoff', None)
    if handoff is None:
        return
    try:
        handoff.sync(owner_authorized=True)
    except Exception:
        runtime._research_asr_hook_failed = True
    else:
        runtime._research_asr_hook_failed = False


def _sync_confirmation(runtime):
    if getattr(runtime, '_voice_confirmation', None) is not None:
        from .voice_confirmation import clear_stale
        clear_stale(runtime)
    bound = getattr(runtime, '_confirmed_voice', None)
    turn = runtime.conversation_turn
    if bound is not None and (bound[0] != turn.generation or turn.state is State.IDLE):
        runtime._confirmed_voice = None
    reply = getattr(runtime, '_voice_reply', None)
    if reply is not None and (reply[0] != turn.generation or turn.state is State.IDLE):
        runtime._voice_reply = None


def begin(runtime, *, owner_authorized=False):
    if owner_authorized is not True:
        return False
    with runtime._lock:
        if runtime.conversation_turn.state is not State.IDLE or not runtime._chat_gate.enter_voice():
            return False
        try:
            return runtime.conversation_activity.begin(owner_authorized=True)
        finally:
            _sync_confirmation(runtime)
            _sync_research(runtime)
            if runtime.conversation_turn.state is State.IDLE:
                runtime._chat_gate.leave_voice()


def advance(runtime, generation, target, *, owner_authorized=False):
    if owner_authorized is not True:
        return False
    if isinstance(target, str):
        try:
            target = State(target)
        except ValueError:
            return False
    with runtime._lock:
        bound = getattr(runtime, '_confirmed_voice', None)
        if target is State.THINKING and bound is not None and not bound[2]:
            return False
        reply = getattr(runtime, '_voice_reply', None)
        if target is State.SPEAKING and reply is not None and reply[2] is None:
            return False
        try:
            return runtime.conversation_activity.advance(generation, target, owner_authorized=True)
        finally:
            _sync_confirmation(runtime)
            _sync_research(runtime)
            if runtime.conversation_turn.state is State.IDLE:
                runtime._chat_gate.leave_voice()


def claim_confirmed(runtime, generation, *, owner_authorized=False):
    """Consume the canonical reviewed text once and enter THINKING."""
    if owner_authorized is not True:
        return None
    with runtime._lock:
        turn = runtime.conversation_turn
        bound = getattr(runtime, '_confirmed_voice', None)
        if (type(generation) is not int or generation != turn.generation
                or turn.state is not State.CONFIRMING or bound is None
                or bound[0] != generation or bound[2]):
            return None
        runtime._confirmed_voice = (generation, bound[1], True)
        try:
            if advance(runtime, generation, State.THINKING, owner_authorized=True):
                return bound[1]
        except BaseException:
            if turn.generation == generation and turn.state is State.CONFIRMING:
                runtime._confirmed_voice = bound
            raise
        if turn.generation == generation and turn.state is State.CONFIRMING:
            runtime._confirmed_voice = bound
        return None


def cancel(runtime, *, owner_authorized=False):
    if owner_authorized is not True:
        return False
    with runtime._lock:
        try:
            return runtime.conversation_activity.cancel(owner_authorized=True)
        finally:
            _sync_confirmation(runtime)
            _sync_research(runtime)
            if runtime.conversation_turn.state is State.IDLE:
                runtime._chat_gate.leave_voice()


def invalidate(runtime):
    """Trusted host only, after successful memory removal under runtime lock."""
    with runtime._lock:
        if runtime.conversation_turn.state is not State.IDLE:
            cancel(runtime, owner_authorized=True)


def complete(runtime, generation, user_text, assistant_text, *, owner_authorized=False):
    """Close an exact speaking generation; return whether dialogue was retained."""
    if owner_authorized is not True or not runtime._lock.acquire(blocking=False):
        return False
    try:
        turn = runtime.conversation_turn
        if type(generation) is not int or generation != turn.generation or turn.state is not State.SPEAKING:
            return False
        bound = getattr(runtime, '_confirmed_voice', None)
        if bound is not None and (bound[0] != generation or not bound[2]
                                  or type(user_text) is not str or user_text != bound[1]):
            return False
        reply = getattr(runtime, '_voice_reply', None)
        if reply is not None and (reply[0] != generation or reply[2] is None
                                  or type(assistant_text) is not str or assistant_text != reply[2]):
            return False
        recorded = False
        try:
            if (runtime.conversation_memory_bridge is not None and not runtime._attachment_context_used
                    and (reply is None or reply[3])):
                recorded = bool(runtime.conversation_memory_bridge.record_completed(generation, user_text, assistant_text))
        except (OSError, ValueError):
            recorded = False
        finally:
            advance(runtime, generation, State.IDLE, owner_authorized=True)
        return recorded
    finally:
        runtime._lock.release()


def recovery_due(runtime, generation, *, owner_authorized=False):
    """Inspect the exact turn's deadline without cancelling or releasing anything."""
    if owner_authorized is not True:
        return False
    with runtime._lock:
        return runtime.conversation_turn.recovery_due(generation)


def interrupt(runtime, generation, *, resources_stopped=False, owner_authorized=False, expired_only=False):
    """Trusted host confirms capture, playback and provider work have stopped.

    A deadline or caller's claim is not independent evidence of that condition.
    Never release another generation or start a new turn implicitly.
    """
    if owner_authorized is not True or resources_stopped is not True:
        return False
    with runtime._lock:
        turn = runtime.conversation_turn
        if type(generation) is not int or generation != turn.generation or turn.state is State.IDLE:
            return False
        if expired_only and not turn.recovery_due(generation):
            return False
        return cancel(runtime, owner_authorized=True)
