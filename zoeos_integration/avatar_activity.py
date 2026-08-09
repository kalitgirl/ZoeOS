from dataclasses import dataclass,asdict
@dataclass
class AvatarActivity:
    state:str; prop:str|None=None; detail:str=""
    def to_dict(self): return asdict(self)
class AvatarActivityController:
    def __init__(self): self.current=AvatarActivity("idle")
    def on_event(self,event_type,source_kind=None,active=False):
        if event_type=="tool_started" and source_kind=="web" and active: self.current=AvatarActivity("web_search","smartphone","live_web_tool_active")
        elif event_type in ("tool_completed","tool_failed") and source_kind=="web": self.current=AvatarActivity("idle",None,"live_web_tool_finished")
        elif event_type=="thinking": self.current=AvatarActivity("thinking")
        return self.current
