"""Translate authoritative turn state into fail-closed shared activity signals."""
from .zoespeech_turn_state import State


class ConversationActivity:
    def __init__(self, turn, activity_bus):
        self.turn = turn
        self.bus = activity_bus
        self._last = None

    def sync(self, *, owner_authorized=False):
        if owner_authorized is not True:
            return False
        state = self.turn.state
        mapping = {
            "microphone": state is State.LISTENING,
            "conversation": state is not State.IDLE,
            "speech_output": state is State.SPEAKING,
        }
        # Report all three even when false, so the registry has explicit knowledge.
        for source, active in mapping.items():
            if not self.bus.report(source, active, owner_authorized=True):
                return False
        self._last = state
        return True

    def begin(self, *, owner_authorized=False):
        if owner_authorized is not True:
            return False
        generation = self.turn.begin()
        if not self.sync(owner_authorized=True):
            self.turn.cancel()
            return False
        return generation

    def advance(self, generation, target, *, owner_authorized=False):
        if owner_authorized is not True:
            return False
        if not self.turn.advance(generation, target):
            return False
        if not self.sync(owner_authorized=True):
            self.turn.cancel()
            return False
        return True

    def cancel(self, *, owner_authorized=False):
        if owner_authorized is not True:
            return False
        self.turn.cancel()
        return self.sync(owner_authorized=True)
