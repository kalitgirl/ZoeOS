import json,sys,tempfile,hashlib,zipfile,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.release_state import ReleaseCandidate
from zoeos_integration.release_controller import ReleasePromotionController
from zoeos_integration.next_step_planner import NextStepPlanner
from zoeos_integration.project_state import ProjectStateSnapshot
root=Path(__file__).resolve().parents[1];tmp=Path(tempfile.mkdtemp())
artifact=tmp/"c.zip"
with zipfile.ZipFile(artifact,"w") as z:z.writestr("x","zoe")
sha=hashlib.sha256(artifact.read_bytes()).hexdigest()
(tmp/"c.sha256").write_text(sha+"  c.zip\n");(tmp/"smoke.json").write_text(json.dumps({"overall":"pass"}))
ctx={"artifact_path":str(artifact),"sha256_path":str(tmp/"c.sha256"),"smoke_result_path":str(tmp/"smoke.json")}
assert ReleasePromotionController().promote(ReleaseCandidate("x","w",str(artifact)),ctx).promoted
(tmp/"bad.sha256").write_text("0"*64+"  c.zip\n");ctx["sha256_path"]=str(tmp/"bad.sha256")
assert not ReleasePromotionController().promote(ReleaseCandidate("y","x",str(artifact)),ctx).promoted
snap=ProjectStateSnapshot(root);a=snap.create(["README.md","NEXT_STEP_POLICY.json"]);b=snap.create(["README.md","NEXT_STEP_POLICY.json"]);assert a==b
plan=NextStepPlanner(root).propose();assert "recommended" in plan
print("v0.5 regression: PASS")
