"""Single semantic behaviour coordinator; outputs targets, not rendered meshes."""
from .speech_face import SpeechFaceController
from .rig_face_targets import packet
from .face_smoothing import SmoothFaceReceiver
from .autonomous_blink import AutonomousBlink, apply_blink
from .context_attention import ContextAttention

class ZoeBehaviour:
    def __init__(self, blink_seed=None):
        self.speech=SpeechFaceController()
        self.blink=AutonomousBlink(blink_seed)
        self.attention=ContextAttention()
        self.receiver=SmoothFaceReceiver()

    def start_speech(self,cues,duration):
        return self.speech.start(cues,duration)

    def stop_speech(self,session):
        return self.speech.stop(session)

    def look_at(self,source,xyz,now,ttl=1.):
        self.attention.request(source,xyz,now=now,ttl=ttl)

    def clear_attention(self,source,now):
        self.attention.clear(source,now)

    def update(self,session,playhead,now,*,playing=True,expression=None):
        from .expression import Expression
        face=self.speech.frame(session,playhead,
            expression=expression if expression is not None else Expression(),
            playing=playing)
        if face is None:
            return None
        p=packet(face,sequence=round(now*1000))
        p=apply_blink(p,self.blink.sample(now))
        self.receiver.accept(p,now)
        return {"face":self.receiver.sample(now),
                "attention":self.attention.sample(now)}
