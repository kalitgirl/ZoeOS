"""Coordinate speech events and independent render ticks; no artwork mutation."""
from .speech_face import SpeechFaceController
from .rig_face_targets import packet
from .face_smoothing import SmoothFaceReceiver
from .face_receiver import number
from .autonomous_blink import AutonomousBlink, apply_blink
from .context_attention import ContextAttention
from .expression import Expression

SPEECH_CHANNELS = ("jaw", "lip_roundness", "lip_spread", "lip_seal",
                   "tongue_tip", "tongue_back", "lip_bite")

class ZoeBehaviour:
    def __init__(self, blink_seed=None):
        self.speech = SpeechFaceController()
        self.blink = AutonomousBlink(blink_seed)
        self.attention = ContextAttention()
        self.receiver = SmoothFaceReceiver()
        self.sequence = 0
        self.session = None
        self.last = 0.
        self.articulation = None

    def _check(self, now):
        if not number(now, self.last, 1e9):
            raise ValueError("Expected monotonic local seconds")

    def start_speech(self, cues, duration):
        self.session = self.speech.start(cues, duration)
        self.articulation = None
        return self.session

    def stop_speech(self, session):
        if session != self.session or session is None:
            return False
        if self.speech.stop(session):
            self.articulation = None
            return True
        return False

    def look_at(self, source, xyz, now, ttl=1.):
        self._check(now)
        self.attention.request(source, xyz, now=now, ttl=ttl)
        self.last = now

    def clear_attention(self, source, now):
        self._check(now)
        self.attention.clear(source, now)
        self.last = now

    def ingest(self, session, playhead, now, *, playing=True, expression=None):
        if session is None or session != self.session:
            return False
        self._check(now)
        face = self.speech.frame(session, playhead,
            expression=expression if expression is not None else Expression(), playing=playing)
        p = packet(face, self.sequence)
        if not self.receiver.accept(p, now):
            return False
        self.sequence += 1
        self.last = now
        self.articulation = (now, p["channels"]) if face.speaking else None
        return True

    def sample(self, now):
        """Render at any cadence, including before the first speech session."""
        self._check(now)
        pose = self.receiver.sample(now)
        # Coarticulation is already evaluated at the actual audio playhead.
        # Do not smooth speech a second time or retain a mouth after expiry.
        fresh = self.articulation is not None and now-self.articulation[0] < self.receiver.receiver.timeout
        for key in SPEECH_CHANNELS:
            pose["channels"][key] = self.articulation[1][key] if fresh else 0.
        pose = apply_blink(pose, self.blink.sample(now))
        self.last = now
        return {"face": pose, "attention": self.attention.sample(now)}

    def update(self, session, playhead, now, *, playing=True, expression=None):
        if not self.ingest(session, playhead, now, playing=playing, expression=expression):
            return None
        return self.sample(now)
