from dataclasses import dataclass,asdict
from pathlib import Path
from collections import Counter
import json
@dataclass
class StepProposal:
    proposal_id:str;title:str;reason:str;risk:str;success_condition:str;required_inputs:list[str];blocked_by:list[str];score:int;executable:bool=False
    def to_dict(self):return asdict(self)
class NextStepPlanner:
    def __init__(self,root):self.root=Path(root)
    def _json(self,name,default=None):
        p=self.root/name
        if not p.exists():return default
        return json.loads(p.read_text(encoding="utf-8"))
    def _ledger(self,name="DEVELOPMENT_LEDGER.jsonl"):
        p=self.root/name
        if not p.exists():return []
        out=[]
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:out.append(json.loads(line))
                except:pass
        return out
    def inspect_state(self):
        manifest=self._json("SELF_INSPECTION_MANIFEST.json",{}) or {}
        required=manifest.get("inspect_before_change",[])
        missing=[x for x in required if not (self.root/x).exists()]
        outcomes=self._ledger();failures=Counter()
        for e in outcomes:
            for c in (e.get("metadata",{}).get("failed_checks") or e.get("failed_checks") or []):failures[c]+=1
        return {"control_files_ok":not missing,"missing_control_files":missing,"prior_outcome_count":len(outcomes),"failure_counts":dict(failures),"required_validation":manifest.get("required_validation",[])}
    def propose(self):
        state=self.inspect_state()
        if not state["control_files_ok"]:
            p=StepProposal("repair_control_files","Repair missing control files","Self-development must not proceed with an incomplete control plane.","low","All inspect_before_change files exist.",state["missing_control_files"],state["missing_control_files"],100,False)
            return {"state":state,"recommended":p.to_dict(),"alternatives":[]}
        props=[]
        common=sorted(state["failure_counts"].items(),key=lambda x:(-x[1],x[0]))
        if common:
            check,count=common[0]
            props.append(StepProposal("harden_"+check,f"Harden repeated check: {check}",f"{check} has failed {count} prior promotion cycle(s).","low",f"A deterministic regression test reproduces and prevents the {check} failure.",[],[],90,False))
        props += [
            StepProposal("add_project_state_snapshot","Add canonical project-state snapshot","A compact machine-readable snapshot will let ZoeOS compare expected and actual project state before proposing edits.","low","Snapshot generation is deterministic and detects a changed/missing control file.",[],[],80,False),
            StepProposal("add_dry_run_change_plan","Add dry-run change-plan validator","Before editing, ZoeOS should validate scope, touched files and required tests.","low","Unsafe or unrelated target files are rejected in a deterministic test.",[],[],75,False)
        ]
        props.sort(key=lambda p:(-p.score,p.proposal_id))
        return {"state":state,"recommended":props[0].to_dict(),"alternatives":[p.to_dict() for p in props[1:]]}
