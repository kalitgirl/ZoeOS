from dataclasses import dataclass,field,asdict
from datetime import datetime,timezone
from enum import Enum
def now():return datetime.now(timezone.utc).isoformat()
class ReleaseStatus(str,Enum):
    DRAFT="draft";VALIDATING="validating";FAILED="failed";PROMOTED="promoted"
@dataclass
class ValidationResult:
    name:str;passed:bool;detail:str="";metadata:dict=field(default_factory=dict);checked_at:str=field(default_factory=now)
@dataclass
class ReleaseCandidate:
    version:str;source_version:str;artifact_path:str;status:ReleaseStatus=ReleaseStatus.DRAFT
    validations:list[ValidationResult]=field(default_factory=list);failure_reason:str|None=None;promoted_at:str|None=None;created_at:str=field(default_factory=now)
    def to_dict(self):
        d=asdict(self);d["status"]=self.status.value;return d
