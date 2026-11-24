"""Experimental frame-level duplex DSP coordinator.

Input is already synchronized mono PCM16 at 16 kHz. In particular, a reference
is NOT proof of alignment or that user speech is present. No audio device,
speaker model or playback cancellation is attached here.
"""
from dataclasses import dataclass
import math
from .voice_activity import VoiceActivity
from .echo_filter import EchoFilter
from .double_talk import DoubleTalkGate
from .residual_echo import suppress
from .duplex import DuplexGate

@dataclass(frozen=True)
class AudioFrame:
    pcm: bytes
    activity: bool
    echo_filter_adapted: bool
    echo_attenuation: float
    interruption_session: int | None
    reason: str

class ConversationAudio:
    """Single-threaded 20 ms frame processor; explicitly gated by evidence."""

    FRAME_SAMPLES = 320
    FRAME_BYTES = 640

    def __init__(self):
        self.vad = VoiceActivity(16000,20)
        self.echo = EchoFilter()
        self.double_talk = DoubleTalkGate()
        self.duplex = DuplexGate()

    def start_speaking(self, session: int):
        self.duplex.speaking(session)

    def stop_speaking(self, session: int):
        self.duplex.stopped(session)

    def reset(self):
        self.vad.reset()
        self.echo.reset()
        self.double_talk.reset()
        self.duplex.stopped(self.duplex.session)

    def process(self, microphone: bytes, *, playback_reference: bytes | None = None,
                alignment_verified: bool = False, correlation: float = 0.,
                user_activity_confirmed: bool = False,
                echo_clean_confirmed: bool = False) -> AudioFrame:
        if not isinstance(microphone,bytes) or len(microphone)!=self.FRAME_BYTES:
            raise ValueError("Expected exactly 20 ms mono 16 kHz PCM16")
        if playback_reference is not None and (not isinstance(playback_reference,bytes) or len(playback_reference)!=self.FRAME_BYTES):
            raise ValueError("Expected matching playback reference frame")
        if any(type(v) is not bool for v in (alignment_verified,user_activity_confirmed,echo_clean_confirmed)):
            raise ValueError("Boolean evidence required")
        if not math.isfinite(correlation) or not 0 <= correlation <= 1:
            raise ValueError("Invalid correlation")
        if alignment_verified and playback_reference is None:
            raise ValueError("Verified alignment requires playback reference")
        if echo_clean_confirmed and (not alignment_verified or playback_reference is None):
            raise ValueError("Echo-clean claim requires aligned reference")

        # Raw VAD is only an audio-activity indicator; echo can trigger it.
        activity = self.vad.feed(microphone)[0]
        if not alignment_verified:
            # A missing/discontinuous reference invalidates prior filter alignment.
            self.echo.reset()
        if playback_reference is None:
            reference_rms = 0.
        else:
            from struct import iter_unpack
            reference_rms = math.sqrt(sum((sample/32768.)**2 for (sample,) in iter_unpack("<h",playback_reference))/self.FRAME_SAMPLES)
        decision = self.double_talk.observe(dt=.02, reference_rms=reference_rms,
            microphone_rms=activity.rms, correlation=correlation,
            user_activity=user_activity_confirmed,alignment_verified=alignment_verified)
        # Never adapt when the actual playback reference is missing or user speech is confirmed.
        if alignment_verified and playback_reference is not None:
            filtered = self.echo.process(microphone,playback_reference,adapt=decision.adapt)
            candidate = filtered.pcm
            adapted = filtered.adapted
        else:
            candidate = microphone
            adapted = False
        # Frame-wide attenuation is unsafe for known user speech.
        result = suppress(candidate,echo_correlation=correlation,
            reference_rms=reference_rms,user_activity=user_activity_confirmed,
            alignment_verified=alignment_verified)
        # Unverified VAD activity is NEVER sufficient to interrupt Zoe.
        interruption = self.duplex.observe(.02,user_activity_confirmed,
            echo_clean_confirmed,user_activity_confirmed)
        return AudioFrame(result.pcm,activity.active,adapted,result.gain,
                          interruption.interrupt_session,decision.reason)
