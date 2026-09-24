import sys,json,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.skill_registry import SkillRegistry
from zoeos_integration.skill_manifest import load_manifest
from zoeos_integration.skill_readiness import SkillReadinessResolver
from zoeos_integration.orchestrator import ZoeOrchestrator
from zoeos_integration.connectivity import ConnectivityState
root=Path(__file__).resolve().parents[1]
r,ids=SkillRegistry.discover(root/'skills')
required={'animation','voice','forge','web_research','file_understanding'}
assert required <= set(ids)
manifests=[load_manifest(p) for p in sorted((root/'skills').glob('*/manifest.json'))]
expected={m.skill_id for m in manifests if m.status!='disabled'}
assert set(ids)==expected and len(ids)==len(expected)
assert not ({m.skill_id for m in manifests if m.status=='disabled'} & set(ids))
if 'imagegen' in ids: assert r.get('imagegen').name=='Zoe ImageGen'
rep=SkillReadinessResolver(r,online=False,granted_permissions={'network.read'}).check('web_research')
assert not rep.ready and 'internet_unavailable' in rep.blockers
rep=SkillReadinessResolver(r,online=True,granted_permissions=set()).check('web_research')
assert not rep.ready and any(x.startswith('permission_missing:') for x in rep.blockers)
rep=SkillReadinessResolver(r,online=True,granted_permissions={'network.read'},healthy_skills=set(ids)).check('web_research')
assert rep.ready,rep
rep=SkillReadinessResolver(r,online=True,granted_permissions={'network.read'},healthy_skills={'animation'}).check('web_research')
assert not rep.ready and 'health_check_not_passing' in rep.blockers
tmp=Path(tempfile.mkdtemp())/'skills';tmp.mkdir()
base=json.loads((root/'skills'/'animation'/'manifest.json').read_text())
a=dict(base);a.update({'skill_id':'a_dep','name':'A','family':'Test','description':'A','permissions':[],'tests':['tests/a.py'],'dependencies':['b_dep']})
b=dict(base);b.update({'skill_id':'b_dep','name':'B','family':'Test','description':'B','permissions':[],'tests':['tests/b.py'],'dependencies':['a_dep']})
for name,data in [('a',a),('b',b)]:
    d=tmp/name;d.mkdir();(d/'manifest.json').write_text(json.dumps(data))
r2,_=SkillRegistry.discover(tmp)
rep=SkillReadinessResolver(r2,online=True).check('a_dep')
assert not rep.ready and any(x.startswith('dependency_not_ready:') for x in rep.blockers)
o=ZoeOrchestrator(r,ConnectivityState(True))
assert o.preflight_skill('web_research',granted_permissions={'network.read'},healthy_skills=set(ids))['ready'] is True
print(json.dumps({
 'v08_auto_discovery_regression':'pass',
 'v09_offline_blocks_web_skill':'pass',
 'v09_permission_gate':'pass',
 'v09_health_gate':'pass',
 'v09_dependency_gate_and_cycle_protection':'pass',
 'v09_orchestrator_preflight':'pass'
},indent=2))
