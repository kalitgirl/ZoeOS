import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.skill_registry import SkillRegistry,SkillSpec
from zoeos_integration.skill_manifest import load_manifest,SkillManifestError
root=Path(__file__).resolve().parents[1]
r,ids=SkillRegistry.discover(root/"skills")
required={"animation","voice","forge","web_research","file_understanding"}
assert required <= set(ids)
assert set(ids) <= required|{"imagegen"}
assert r.get("voice").name=="ZoeVoiceGen"
if "imagegen" in ids: assert r.get("imagegen").name=="Zoe ImageGen"
assert "web_research" not in {s.skill_id for s in r.available(False)}
assert "web_research" in {s.skill_id for s in r.available(True)}
try:
 x=SkillRegistry([SkillSpec("x","X","X","X")]);x.register(SkillSpec("x","Y","Y","Y"));raise AssertionError
except ValueError as e:assert "duplicate_skill_id" in str(e)
tmp=Path(tempfile.mkdtemp()); bad=json.loads((root/"skills"/"animation"/"manifest.json").read_text());bad["independent_app"]=True
p=tmp/"manifest.json";p.write_text(json.dumps(bad))
try:load_manifest(p);raise AssertionError
except SkillManifestError:pass
skills=tmp/"skills";skills.mkdir();new=dict(bad);new.update({"independent_app":False,"skill_id":"vision","name":"Zoe Vision","family":"Vision","description":"Vision analysis","inputs":["image"],"outputs":["analysis"],"permissions":["files.read"],"tests":["tests/vision.py"],"requires_internet":False})
(skills/"vision").mkdir();(skills/"vision"/"manifest.json").write_text(json.dumps(new));(skills/"vision"/"SKILL.md").write_text("---\nname: vision\ndescription: Analyze images.\n---\n\n# Zoe Vision\n")
r2,ids2=SkillRegistry.discover(skills);assert ids2==["vision"] and r2.get("vision")
missing=tmp/"missing";missing.mkdir();(missing/"manifest.json").write_text(json.dumps(new))
try:SkillRegistry.discover(tmp);raise AssertionError
except SkillManifestError as e:assert "missing_or_empty_SKILL.md" in str(e)
print(json.dumps({"v07_registry_compatibility":"pass","v08_auto_discovery":"pass","v08_duplicate_id_rejected":"pass","v08_independent_app_rejected":"pass","v08_drop_in_skill_without_central_edit":"pass","v08_offline_filter_preserved":"pass","skill_package_file_required":"pass"},indent=2))
