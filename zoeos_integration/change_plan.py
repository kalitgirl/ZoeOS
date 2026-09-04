from __future__ import annotations
from dataclasses import dataclass, field, asdict
from pathlib import PurePosixPath
import fnmatch
DEFAULT_ALLOWED_PREFIXES=("zoeos_integration/","tests/")
DEFAULT_ALLOWED_ROOT_FILES={"README.md","SELF_DEVELOPMENT_ORCHESTRATION.md","SELF_INSPECTION_MANIFEST.json","RELEASE_PROMOTION_POLICY.json","NEXT_STEP_POLICY.json","NEXT_STEP_PROPOSAL.json","NEXT_STEP_CAPABILITY_BACKLOG.json","HOST_CAPABILITY_MANIFEST.json","CONNECTOR_REGISTRATION_GUIDE.md","CHANGE_PLAN_POLICY.json","CHANGE_PLAN_RESULT.json","SMOKE_TEST_RESULT.json","CHECKSUMS.txt"}
DEFAULT_BLOCKED_PATTERNS=(".git/*",".github/workflows/*",".env",".env.*","*.pem","*.key","*credentials*","*secret*","dependencies/*")
@dataclass
class ChangePlan:
    title:str;touched_files:list[str];required_tests:list[str];commands:list[str]=field(default_factory=list);reason:str="";success_condition:str=""
    def to_dict(self):return asdict(self)
@dataclass
class ChangePlanDecision:
    accepted:bool;errors:list[str];warnings:list[str];normalized_files:list[str]
    def to_dict(self):return asdict(self)
class ChangePlanValidator:
    def __init__(self,*,max_files=20,allowed_prefixes=DEFAULT_ALLOWED_PREFIXES,allowed_root_files=DEFAULT_ALLOWED_ROOT_FILES,blocked_patterns=DEFAULT_BLOCKED_PATTERNS,allow_commands=False):
        self.max_files=int(max_files);self.allowed_prefixes=tuple(allowed_prefixes);self.allowed_root_files=set(allowed_root_files);self.blocked_patterns=tuple(blocked_patterns);self.allow_commands=bool(allow_commands)
    @staticmethod
    def _normalize(path):
        raw=(path or "").replace("\\","/").strip()
        if not raw:raise ValueError("empty_path")
        p=PurePosixPath(raw)
        if p.is_absolute():raise ValueError("absolute_path")
        if any(part in ("",".","..") for part in p.parts):raise ValueError("path_traversal")
        return p.as_posix()
    def _allowed(self,path):return path in self.allowed_root_files or any(path.startswith(x) for x in self.allowed_prefixes)
    def _blocked(self,path):return any(fnmatch.fnmatch(path.lower(),pat.lower()) for pat in self.blocked_patterns)
    def validate(self,plan):
        errors=[];warnings=[];normalized=[]
        if not plan.title.strip():errors.append("missing_title")
        if not plan.reason.strip():warnings.append("missing_reason")
        if not plan.success_condition.strip():errors.append("missing_success_condition")
        if not plan.required_tests:errors.append("missing_required_tests")
        if plan.commands and not self.allow_commands:errors.append("commands_not_allowed")
        if not plan.touched_files:errors.append("no_touched_files")
        if len(plan.touched_files)>self.max_files:errors.append(f"too_many_files:{len(plan.touched_files)}>{self.max_files}")
        seen=set()
        for raw in plan.touched_files:
            try:path=self._normalize(raw)
            except ValueError as e:errors.append(f"invalid_path:{raw}:{e}");continue
            if path in seen:warnings.append(f"duplicate_file:{path}");continue
            seen.add(path);normalized.append(path)
            if self._blocked(path):errors.append(f"blocked_path:{path}")
            elif not self._allowed(path):errors.append(f"out_of_scope_path:{path}")
        return ChangePlanDecision(not errors,errors,warnings,sorted(normalized))
