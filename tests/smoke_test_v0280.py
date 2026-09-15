import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.self_change_preflight import SelfChangePreflight

tmp=Path(tempfile.mkdtemp())
(tmp/'zoeos_integration').mkdir(); (tmp/'tests').mkdir()
(tmp/'README.md').write_text('readme')
(tmp/'SELF_INSPECTION_MANIFEST.json').write_text('{}')
(tmp/'SNAPSHOT_CHANGE_GUARD_POLICY.json').write_text('{}')
(tmp/'zoeos_integration'/'target.py').write_text('old')

inspection={'inspect_before_change':['README.md','SELF_INSPECTION_MANIFEST.json','SNAPSHOT_CHANGE_GUARD_POLICY.json']}
policy={'max_files':4,'allowed_prefixes':['zoeos_integration/','tests/'],'protected_paths':[],'required_tests':['smoke','compile']}
preflight=SelfChangePreflight(tmp,inspection,policy)
proposal={'proposal_id':'harden_target','title':'Harden target','reason':'test','success_condition':'smoke passes','executable':False}

bundle=preflight.prepare(proposal,touched_files=['zoeos_integration/target.py'],system_version='0.28.0')
assert bundle['report']['ready_to_stage'] is True
assert len(bundle['report']['snapshot_fingerprint'])==64
assert len(bundle['report']['plan_fingerprint'])==64
assert bundle['plan']['required_tests']==['smoke','compile']
assert 'readme' not in json.dumps(bundle['snapshot'])
assert preflight.revalidate(bundle)['ready_to_stage'] is True

(tmp/'README.md').write_text('changed')
stale=preflight.revalidate(bundle)
assert stale['ready_to_stage'] is False and 'project_state_drift' in stale['reasons']
(tmp/'README.md').write_text('readme')

tampered=json.loads(json.dumps(bundle)); tampered['plan']['title']='different'
bad=preflight.revalidate(tampered)
assert bad['ready_to_stage'] is False and 'plan_fingerprint_mismatch' in bad['reasons']

(tmp/'SELF_INSPECTION_MANIFEST.json').unlink()
missing=preflight.prepare(proposal,touched_files=['zoeos_integration/target.py'])
assert missing['report']['ready_to_stage'] is False
assert 'missing_control_file:SELF_INSPECTION_MANIFEST.json' in missing['report']['reasons']
(tmp/'SELF_INSPECTION_MANIFEST.json').write_text('{}')

exec_proposal=dict(proposal); exec_proposal['executable']=True
refused=preflight.prepare(exec_proposal,touched_files=['zoeos_integration/target.py'])
assert refused['report']['ready_to_stage'] is False
assert 'planner_proposal_must_be_advisory' in refused['report']['reasons']

unsafe=preflight.prepare(proposal,touched_files=['outside.txt'])
assert unsafe['report']['ready_to_stage'] is False
assert any(x.startswith('target_outside_allowed_scope:') for x in unsafe['report']['reasons'])

print(json.dumps({'prepared_snapshot_bound_plan':'pass','required_tests_inherited':'pass','hash_only_snapshot_preserved':'pass','preflight_revalidation':'pass','state_drift_invalidates_bundle':'pass','plan_mutation_detected':'pass','missing_control_file_fails_closed':'pass','executable_proposal_refused':'pass','v027_guard_scope_preserved':'pass'},indent=2))
