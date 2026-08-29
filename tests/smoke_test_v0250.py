import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.runtime_state import RuntimeState,RuntimeStateStore
from zoeos_integration.task_graph import TaskNode,TaskGraph
from zoeos_integration.workspace import ProjectWorkspace
from zoeos_integration.workflow_templates import WorkflowTemplate,WorkflowTemplateStore
from zoeos_integration.capability_policy import CapabilityPolicy
from zoeos_integration.resumable_workflow import ResumableWorkflowRunner
from zoeos_integration.module_version_contract import validate_module_version_contract

tmp=Path(tempfile.mkdtemp())
sp=tmp/'state.json'; store=RuntimeStateStore(sp)
store.save(RuntimeState('project1',installed_skills=['voice','forge'],connectivity_mode='online'))
assert store.load().project_id=='project1'
t=json.loads(sp.read_text()); t['state']['connectivity_mode']='offline'; sp.write_text(json.dumps(t))
try: store.load(); raise AssertionError('tampered state accepted')
except ValueError as e: assert str(e)=='runtime_state_integrity_error'

graph=TaskGraph([TaskNode('prepare','voice'),TaskNode('forge','forge',('prepare',)),TaskNode('animate','animation',('forge',))])
assert graph.topological_order()==['prepare','forge','animate']
try: TaskGraph([TaskNode('a','x',('b',)),TaskNode('b','y',('a',))]); raise AssertionError('cycle accepted')
except ValueError as e: assert str(e)=='dependency_cycle'

ws=ProjectWorkspace(tmp/'projects','p1'); asset=ws.project_root/'audio.wav'; asset.write_bytes(b'RIFFfake')
a=ws.register_file(asset,producer_skill='voice',source_execution_id='exec_1')
assert a.sha256 and ws.verify_artifacts()['ok']
asset.write_bytes(b'changed'); assert not ws.verify_artifacts()['ok']

templates=WorkflowTemplateStore(tmp/'templates.json')
templates.save(WorkflowTemplate('voice_to_animation','voice then animate',graph.to_manifest()))
assert templates.recommend()==[]
templates.record_outcome('voice_to_animation',True); templates.record_outcome('voice_to_animation',True)
assert len(templates.recommend())==1 and templates.recommend()[0].confidence==1.0

policy=CapabilityPolicy({'network.read'})
assert policy.validate_request(['network.read']).allowed
assert not policy.validate_request(['files.write']).allowed
assert not policy.validate_request([],{'api_key':'x'}).allowed

checkpoint=tmp/'workflow.json'; runner=ResumableWorkflowRunner(graph,checkpoint); calls=[]
def voice(n): calls.append(n.task_id)
def forge(n): calls.append(n.task_id)
def fail(n): calls.append(n.task_id); raise RuntimeError('renderer unavailable')
first=runner.run('wf1',{'voice':voice,'forge':forge,'animation':fail})
assert first.status=='failed' and first.completed==['prepare','forge'] and first.failed_task=='animate'
def animate(n): calls.append(n.task_id)
second=runner.run('wf1',{'voice':voice,'forge':forge,'animation':animate})
assert second.status=='succeeded' and second.completed==['prepare','forge','animate']
assert calls.count('prepare')==1 and calls.count('forge')==1 and calls.count('animate')==2
rolled=runner.rollback_to('wf1',1); assert rolled.status=='rolled_back' and rolled.completed==['prepare']

root=Path(__file__).resolve().parents[1]
system=json.loads((root/'ZOEOS_SYSTEM_MANIFEST.json').read_text())
core=json.loads((root/'CORE_ORCHESTRATION_MANIFEST.json').read_text())
voice_current=json.loads((root/'modules/ZoeVoiceGen/CURRENT.json').read_text())
voice_contract=validate_module_version_contract(
    system,voice_current,
    system_key='zoevoicegen',module_name='ZoeVoiceGen',minimum_compatible_version='1.2'
)
assert tuple(int(x) for x in core['component_version'].split('.')) >= (0,25,0)
assert voice_contract['compatible'] is True
assert system['zoeforge']['engine']=='ZoeForge v1.1 / Hunyuan3D-2mv'
assert system['interface']['zoevoicegen_preferred_speech_output'] is True
assert system['internet']['phone_animation_requires_ready_started_web_execution'] is True
assert core['truthfulness']['unfinished_media_engines_are_not_marked_complete'] is True

print(json.dumps({
 'v025_or_later_manifest_compatibility':'pass',
 'atomic_runtime_state':'pass','runtime_state_tamper_detection':'pass',
 'deterministic_task_graph':'pass','cycle_rejection':'pass',
 'workspace_artifact_provenance':'pass','artifact_tamper_detection':'pass',
 'workflow_template_learning':'pass','capability_permission_gate':'pass',
 'secret_metadata_rejection':'pass','resumable_workflow':'pass',
 'completed_tasks_not_rerun':'pass','rollback_checkpoint':'pass',
 'v014_voice_contract_preserved':'pass','zoeforge_contract_preserved':'pass',
 'truthful_animation_status_preserved':'pass'
},indent=2))
