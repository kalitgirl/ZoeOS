"""Owner-authorized research ASR handoff; never changes live turn state."""
from dataclasses import dataclass
from .zoespeech_turn_state import State


@dataclass(frozen=True)
class Binding:
    turn_generation: int
    asr_generation: int


class ResearchHandoff:
    """Lock order: runtime then admission. Never hold runtime lock during inference."""
    def __init__(self, runtime, admission):
        self._runtime = runtime
        self._admission = admission
        self._binding = None

    def _listening(self, generation):
        turn = self._runtime.conversation_turn
        return (type(generation) is int and generation == turn.generation
                and turn.state is State.LISTENING)

    def bind(self, generation, *, owner_authorized=False):
        if owner_authorized is not True:
            return None
        with self._runtime._lock:
            if not self._listening(generation):
                return None
            self._binding = Binding(generation, self._admission.begin())
            return self._binding

    def sync(self, *, owner_authorized=False):
        """Reconcile an opted-in hook with authoritative state, without inference."""
        if owner_authorized is not True:
            return None
        with self._runtime._lock:
            turn = self._runtime.conversation_turn
            if turn.state is not State.LISTENING:
                self._revoke()
                return None
            if self._binding is not None and self._binding.turn_generation == turn.generation:
                return self._binding
            self._revoke()
            return self.bind(turn.generation, owner_authorized=True)

    def claim(self, binding, ticket, *, owner_authorized=False):
        """Consume research evidence only; never authorize text, speech or memory."""
        if owner_authorized is not True:
            return False
        with self._runtime._lock:
            if binding is None or binding is not self._binding:
                return False
            if not self._listening(binding.turn_generation):
                self._revoke()
                return False
            if getattr(ticket, 'generation', None) != binding.asr_generation:
                return False
            return self._admission.claim(ticket)

    def _revoke(self):
        binding, self._binding = self._binding, None
        if binding is not None:
            self._admission.cancel(binding.asr_generation)

    def revoke(self, binding, *, owner_authorized=False):
        if owner_authorized is not True:
            return False
        with self._runtime._lock:
            if binding is None or binding is not self._binding:
                return False
            self._revoke()
            return True
