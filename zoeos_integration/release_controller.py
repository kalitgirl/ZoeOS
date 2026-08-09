from dataclasses import dataclass,asdict
from datetime import datetime,timezone
from pathlib import Path
import json
from .release_state import ReleaseStatus
from .validation import default_registry
@dataclass
class PromotionDecision:
    promoted:bool;status:str;failed_checks:list[str];passed_checks:list[str];detail:str
    def to_dict(self):return asdict(self)
class ReleasePromotionController:
    def __init__(self,required_checks=None,registry=None,state_path=None,learning_hook=None):
        self.required_checks=required_checks or ["artifact_exists","smoke_tests","external_sha256","zip_crc"]
        self.registry=registry or default_registry();self.state_path=Path(state_path) if state_path else None;self.learning_hook=learning_hook
    def _persist(self,c,d=None):
        if self.state_path:
            self.state_path.parent.mkdir(parents=True,exist_ok=True)
            self.state_path.write_text(json.dumps({"candidate":c.to_dict(),"decision":d.to_dict() if d else None},indent=2)+"\n")
    def promote(self,c,ctx):
        c.status=ReleaseStatus.VALIDATING;c.validations=[]
        for n in self.required_checks:c.validations.append(self.registry.run(n,ctx))
        fail=[v.name for v in c.validations if not v.passed];passed=[v.name for v in c.validations if v.passed]
        if fail:
            c.status=ReleaseStatus.FAILED;c.failure_reason="failed_checks: "+", ".join(fail);d=PromotionDecision(False,"failed",fail,passed,c.failure_reason)
        else:
            c.status=ReleaseStatus.PROMOTED;c.promoted_at=datetime.now(timezone.utc).isoformat();d=PromotionDecision(True,"promoted",[],passed,"candidate_promoted")
        self._persist(c,d)
        if self.learning_hook:
            try:self.learning_hook({"event_type":"release_promotion_outcome","version":c.version,"source_version":c.source_version,"promoted":d.promoted,"failed_checks":d.failed_checks,"passed_checks":d.passed_checks})
            except:pass
        return d
