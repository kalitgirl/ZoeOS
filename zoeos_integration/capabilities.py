from dataclasses import dataclass, field, asdict
@dataclass(frozen=True)
class CapabilitySpec:
    name:str; source_kind:str; read_only:bool=True; requires_connection:bool=True
    description:str=""; aliases:tuple[str,...]=()
@dataclass
class CapabilityState:
    spec:CapabilitySpec; connected:bool=False; enabled:bool=True; metadata:dict=field(default_factory=dict)
    def available(self): return bool(self.enabled and (self.connected or not self.spec.requires_connection))
    def to_dict(self):
        d=asdict(self); d["available"]=self.available(); return d
SOURCE_ALIASES={"internet":"web","browser":"web","drive":"files","documents":"files","gmail":"email","outlook":"email","schedule":"calendar","github":"code","repo":"code","hardware":"device"}
def canonical_source(x):
    k=(x or "").strip().lower()
    return SOURCE_ALIASES.get(k,k)
