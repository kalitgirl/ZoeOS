"""Session-local conversation lifecycle; no I/O or execution authority."""
from enum import Enum


class State(Enum):
    IDLE = "idle"
    LISTENING = "listening"
    CONFIRMING = "confirming"
    THINKING = "thinking"
    SPEAKING = "speaking"


class TurnState:
    def __init__(self):
        self.state = State.IDLE
        self.generation = 0

    def begin(self):
        if self.state is not State.IDLE:
            raise ValueError("turn_already_active")
        self.generation += 1
        self.state = State.LISTENING
        return self.generation

    def advance(self, generation, target):
        if type(generation) is not int or generation != self.generation:
            return False
        allowed = {
            State.LISTENING: State.CONFIRMING,
            State.CONFIRMING: State.THINKING,
            State.THINKING: State.SPEAKING,
            State.SPEAKING: State.IDLE,
        }
        if not isinstance(target, State) or allowed.get(self.state) is not target:
            return False
        self.state = target
        return True

    def cancel(self):
        self.generation += 1
        self.state = State.IDLE

    def snapshot(self):
        return {"generation": self.generation, "state": self.state.value,
                "microphone_allowed": self.state is State.LISTENING,
                "speech_allowed": self.state is State.SPEAKING}
