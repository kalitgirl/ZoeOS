"""Duplex control policy; no acoustic echo cancellation or speaker inference."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class DuplexDecision:
    interrupt_session: int | None
    listening: bool
    reason: str

class DuplexGate:
    def __init__(self, confirmation_seconds: float = .16):
        if not math.isfinite(confirmation_seconds) or not .04 <= confirmation_seconds <= 2:
            raise ValueError("Invalid confirmation duration")
        self.confirmation = confirmation_seconds
        self.session = None
        self.accumulated = 0.0
        self.requested = False

    def speaking(self, session: int):
        if type(session) is not int or session <= 0:
            raise ValueError("Invalid speech session")
        if session != self.session:
            self.session = session
            self.accumulated = 0.0
            self.requested = False

    def stopped(self, session: int):
        if session == self.session:
            self.session = None
            self.accumulated = 0.0
            self.requested = False

    def observe(self, dt: float, speech: bool, echo_clean: bool,
                user_confirmed: bool = False) -> DuplexDecision:
        if not math.isfinite(dt) or not 0 < dt <= .1:
            raise ValueError("Expected a short positive audio frame")
        if any(type(v) is not bool for v in (speech,echo_clean,user_confirmed)):
            raise ValueError("Expected boolean evidence")
        if self.session is None:
            return DuplexDecision(None,True,"idle")
        if self.requested:
            return DuplexDecision(None,True,"interruption_pending")
        if speech and echo_clean and user_confirmed:
            self.accumulated += dt
        else:
            self.accumulated = 0.0
        if self.accumulated + 1e-9 >= self.confirmation:
            self.requested = True
            return DuplexDecision(self.session,True,"confirmed_user_speech")
        return DuplexDecision(None,True,"awaiting_verified_user_speech")
