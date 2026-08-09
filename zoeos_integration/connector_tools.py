from .capabilities import CapabilitySpec,CapabilityState,canonical_source
from .evidence import normalize_evidence
class ConnectorTool:
    def __init__(self,spec,retrieve_callback=None,availability_callback=None,connected=False,enabled=True,priority=50,metadata=None):
        self.spec=spec;self.name=spec.name;self.source_kind=canonical_source(spec.source_kind);self.retrieve_callback=retrieve_callback
        self.availability_callback=availability_callback;self.priority=priority
        self.state=CapabilityState(spec,connected,enabled,metadata or {})
    def available(self):
        if not self.state.enabled:return False
        if self.availability_callback:
            try:self.state.connected=bool(self.availability_callback())
            except:self.state.connected=False
        return self.state.available()
    def retrieve(self,q,p,c):
        if not self.available() or self.retrieve_callback is None:return []
        return [normalize_evidence(x,self.source_kind,self.name) for x in (self.retrieve_callback(q,p,c) or [])]
    def status(self):self.available();return self.state.to_dict()
def callback_tool(name,source_kind,callback,*,availability=None,connected=False,read_only=True,requires_connection=True,description="",aliases=(),priority=50,metadata=None):
    return ConnectorTool(CapabilitySpec(name,canonical_source(source_kind),read_only,requires_connection,description,tuple(aliases)),callback,availability,connected,True,priority,metadata)
