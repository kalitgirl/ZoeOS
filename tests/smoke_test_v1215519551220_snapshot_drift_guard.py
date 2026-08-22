import copy,hashlib,json
from zoeos_integration.snapshot_drift_guard import SnapshotDriftGuard,SnapshotDriftGuardError
def h(v): return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def snap(branch='agent/example',head='a'*40,clean=True,files=None,repo='kalitgirl/ZoeOS'):
    s={'schema_version':1,'component_version':'1.21.5.5.19.55.12.19','record_kind':'zoeos_project_state_snapshot','repository_full_name':repo,'branch':branch,'head_sha':head,'working_tree_clean':clean,'file_count':2,'files':files or [{'path':'a.py','bytes':10,'sha256':'1'*64},{'path':'b.py','bytes':20,'sha256':'2'*64}],'inspection_only':True,'execution_authorized':False,'repository_mutation_authorized':False,'network_authorized':False,'project_command_authorized':False,'push_authorized':False,'merge_authorized':False,'release_authorized':False,'promotion_authorized':False}
    s['snapshot_fingerprint']=h(s); return s
g=SnapshotDriftGuard(); n=0
b=snap(); d=g.compare(b,snap(),component_version='1.21.5.5.19.55.12.20'); assert not d['drift_detected'] and d['safe_to_reuse_bound_plan']; n+=1
assert g.verify(d); n+=1
cf=[{'path':'a.py','bytes':11,'sha256':'3'*64},{'path':'b.py','bytes':20,'sha256':'2'*64}]
d2=g.compare(b,snap(head='b'*40,files=cf),component_version='x'); assert d2['modified_files']==['a.py'] and 'head_sha_changed' in d2['blockers']; n+=1
d3=g.compare(b,snap(branch='agent/other'),component_version='x'); assert d3['branch_changed'] and not d3['safe_to_reuse_bound_plan']; n+=1
d4=g.compare(b,snap(clean=False),component_version='x'); assert 'current_working_tree_not_clean' in d4['blockers']; n+=1
t=copy.deepcopy(b); t['head_sha']='c'*40
try: g.compare(t,snap(),component_version='x'); raise AssertionError()
except SnapshotDriftGuardError: n+=1
try: g.compare(b,snap(repo='someone/Else'),component_version='x'); raise AssertionError()
except SnapshotDriftGuardError: n+=1
td=dict(d2); td['safe_to_reuse_bound_plan']=True; assert not g.verify(td); n+=1
assert all(d[k] is False for k in ('execution_authorized','repository_mutation_authorized','network_authorized','project_command_authorized','push_authorized','merge_authorized','release_authorized','promotion_authorized')); n+=1
print(f'PASS: {n} checks')
