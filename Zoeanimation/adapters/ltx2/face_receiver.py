"""Validate and receive semantic facial targets, without touching artwork."""
import math

CHANNELS = (
    "blink", "jaw", "lip_roundness", "lip_spread", "lip_seal",
    "tongue_tip", "tongue_back", "lip_bite", "brow_raise", "brow_furrow",
    "cheek_raise", "smile", "frown", "expression_jaw",
)

def number(value, low, high):
    return type(value) in (int, float) and math.isfinite(value) and low <= value <= high

def normalized(data):
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1 or data.get("type") != "semantic_face":
        raise ValueError("Unsupported face packet")
    session, sequence = data.get("session"), data.get("sequence")
    if type(session) is not int or session <= 0 or type(sequence) is not int or sequence < 0:
        raise ValueError("Invalid packet ordering")
    if not number(data.get("position_seconds"),0,1e9) or type(data.get("speaking")) is not bool:
        raise ValueError("Invalid playback state")
    c = data.get("channels")
    if not isinstance(c,dict) or set(c) != set(CHANNELS) or any(not number(c[k],0,1) for k in CHANNELS):
        raise ValueError("Invalid channels")
    tilt = data.get("head_tilt_degrees")
    if not number(tilt,-15,15):
        raise ValueError("Invalid tilt")
    lashes = data.get("eyelashes")
    if not isinstance(lashes,dict) or lashes.get("visible") is not True or lashes.get("attachment") != "upper_lid":
        raise ValueError("Invalid eyelash state")
    lids = data.get("lids")
    if not isinstance(lids,dict) or set(lids) != {"left","right"}:
        raise ValueError("Invalid eyelids")
    for lid in lids.values():
        if not isinstance(lid,dict) or set(lid) != {"upper_travel","lower_travel"} or any(not number(x,0,1) for x in lid.values()):
            raise ValueError("Invalid eyelid travel")
        if not math.isclose(lid["upper_travel"]+lid["lower_travel"],c["blink"],abs_tol=1e-6):
            raise ValueError("Inconsistent lid closure")
    return {"version":1,"type":"semantic_face","session":session,"sequence":sequence,
            "position_seconds":data["position_seconds"],"speaking":data["speaking"],
            "channels":dict(c),"lids":{k:dict(v) for k,v in lids.items()},
            "eyelashes":{"visible":True,"attachment":"upper_lid"},"head_tilt_degrees":tilt}

class FaceReceiver:
    """Caller supplies monotonic local seconds, not the audio playback clock."""
    def __init__(self, timeout=.25):
        if not number(timeout,.05,5):
            raise ValueError("Invalid timeout")
        self.timeout=timeout
        self.session=0
        self.sequence=-1
        self.last_time=None
        self.target=None

    def accept(self,data,now):
        self._check_time(now)
        p=normalized(data)
        if p["session"] < self.session or (p["session"] == self.session and p["sequence"] <= self.sequence):
            return False
        self.session,self.sequence=p["session"],p["sequence"]
        self.last_time,self.target=now,p
        return True

    def _check_time(self,now):
        if not number(now,0,1e12) or (self.last_time is not None and now < self.last_time):
            raise ValueError("Invalid monotonic timestamp")

    def sample(self,now):
        self._check_time(now)
        if self.target is None or now-self.last_time >= self.timeout:
            return {"active":False,"channels":dict.fromkeys(CHANNELS,0.),
                    "lids":{k:{"upper_travel":0.,"lower_travel":0.} for k in ("left","right")},
                    "eyelashes":{"visible":True,"attachment":"upper_lid"},
                    "head_tilt_degrees":0.}
        p=normalized(self.target)
        p["active"]=True
        return p
