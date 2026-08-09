from dataclasses import dataclass,asdict
@dataclass
class ConnectivityState:
    internet_available:bool; permission_granted:bool=True; degraded:bool=False
    @property
    def live_web_available(self): return bool(self.internet_available and self.permission_granted)
    @property
    def mode(self): return "degraded" if self.live_web_available and self.degraded else ("online" if self.live_web_available else "offline")
    def to_dict(self):
        d=asdict(self); d["live_web_available"]=self.live_web_available; d["mode"]=self.mode; return d
