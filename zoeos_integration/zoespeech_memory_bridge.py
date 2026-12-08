"""Session-owned bridge; callers must enforce owner access and serialise events."""
from .zoespeech_turn_state import State, TurnState


class ConversationMemoryBridge:
    def __init__(self, memory, turn: TurnState):
        self.memory = memory
        self.turn = turn
        self._recorded = None

    def record_completed(self, generation, user, assistant):
        """Record generated dialogue, not proof of audible delivery."""
        if (type(generation) is not int or generation != self.turn.generation
                or self.turn.state is not State.SPEAKING
                or self._recorded == generation):
            return False
        # Consume once even when the underlying privacy filter rejects text.
        self._recorded = generation
        return self.memory.record(user, assistant)
