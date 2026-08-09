from .capabilities import canonical_source
class CapabilityBroker:
    def __init__(self,registry):self.registry=registry
    def missing_sources(self,sources):
        out=[]
        for s in sources or []:
            s=canonical_source(s)
            if s in ("memory","planning","reasoning","local_knowledge"):continue
            if not self.registry.for_source(s):out.append(s)
        return sorted(set(out))
    def route_plan(self,p):
        selected=[canonical_source(x) for x in p.get("selected_sources",[])]
        return {"selected_sources":selected,"available_sources":[s for s in selected if self.registry.for_source(s)],"missing_sources":self.missing_sources(selected)}
