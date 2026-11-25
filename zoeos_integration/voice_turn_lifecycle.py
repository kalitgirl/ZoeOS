"""Serialize voice lifecycle and share admission with ordinary text chat."""
from .zoespeech_turn_state import State


def begin(runtime, *, owner_authorized=False):
    if owner_authorized is not True:
        return False
    with runtime._lock:
        if runtime.conversation_turn.state is not State.IDLE or not runtime._chat_gate.enter_voice():
            return False
        try:
            return runtime.conversation_activity.begin(owner_authorized=True)
        finally:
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
        try:
            return runtime.conversation_activity.advance(generation, target, owner_authorized=True)
        finally:
            if runtime.conversation_turn.state is State.IDLE:
                runtime._chat_gate.leave_voice()


def cancel(runtime, *, owner_authorized=False):
    if owner_authorized is not True:
        return False
    with runtime._lock:
        try:
            return runtime.conversation_activity.cancel(owner_authorized=True)
        finally:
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
        recorded = False
        try:
            if runtime.conversation_memory_bridge is not None and not runtime._attachment_context_used:
                recorded = bool(runtime.conversation_memory_bridge.record_completed(generation, user_text, assistant_text))
        except (OSError, ValueError):
            recorded = False
        finally:
            advance(runtime, generation, State.IDLE, owner_authorized=True)
        return recorded
    finally:
        runtime._lock.release()
