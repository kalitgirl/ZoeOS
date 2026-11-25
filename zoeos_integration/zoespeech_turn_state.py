"""Session-local conversation lifecycle; no I/O or execution authority."""
from enum import Enum
from time import monotonic

MAX_TURN_SECONDS = 600


class State(Enum):
    IDLE = "idle"
    LISTENING = "listening"
    CONFIRMING = "confirming"
    THINKING = "thinking"
    SPEAKING = "speaking"


class TurnState:
    def __init__(self, *, clock=monotonic):
        self.state = State.IDLE
        self.generation = 0
        self._clock = clock
        self._started_at = None

    def begin(self):
        if self.state is not State.IDLE:
            raise ValueError("turn_already_active")
        self._started_at = self._clock()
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
        if target is State.IDLE:
            self._started_at = None
        return True

    def cancel(self):
        self.generation += 1
        self.state = State.IDLE
        self._started_at = None

    def recovery_due(self, generation):
        """A timeout is advisory; it never proves external work has stopped."""
        return (type(generation) is int and generation == self.generation
                and self.state is not State.IDLE and self._started_at is not None
                and self._clock() - self._started_at >= MAX_TURN_SECONDS)

    def snapshot(self):
        return {"generation": self.generation, "state": self.state.value,
                "microphone_allowed": self.state is State.LISTENING,
                "speech_allowed": self.state is State.SPEAKING}
