import copy,hashlib,json
from zoeos_integration.self_inspection_snapshot import SelfInspectionSnapshotBuilder,SelfInspectionSnapshotError
b=SelfInspectionSnapshotBuilder(); n=0
s={'repository_full_name':'kalitgirl/ZoeOS','branch':'agent/cognitive-example','head_sha':'a'*40,'working_tree_clean':True,'files':[{'path':'zoeos_integration/core.py','bytes':120,'sha256':'1'*64},{'path':'tests/smoke.py','bytes':80,'sha256':'2'*64}]}
x=b.build(s,component_version='1.21.5.5.19.55.12.19'); assert x['file_count']==2; n+=1
assert x['files'][0]['path']=='tests/smoke.py'; n+=1
assert b.verify(x); n+=1
assert x['inspection_only'] is True; n+=1
assert all(x[k] is False for k in ('execution_authorized','repository_mutation_authorized','network_authorized','project_command_authorized','push_authorized','merge_authorized','release_authorized','promotion_authorized')); n+=1
q=copy.deepcopy(s); q['files'][0]['path']='../escape.py'
try: b.build(q,component_version='x'); raise AssertionError()
except SelfInspectionSnapshotError: n+=1
q=copy.deepcopy(s); q['files'][0]['sha256']='bad'
try: b.build(q,component_version='x'); raise AssertionError()
except SelfInspectionSnapshotError: n+=1
q=copy.deepcopy(s); q['files'].append(copy.deepcopy(q['files'][0]))
try: b.build(q,component_version='x'); raise AssertionError()
except SelfInspectionSnapshotError: n+=1
q=copy.deepcopy(x); q['head_sha']='b'*40; assert not b.verify(q); n+=1
q=copy.deepcopy(x); q['files'].reverse(); q.pop('snapshot_fingerprint'); q['snapshot_fingerprint']=hashlib.sha256(json.dumps(q,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest(); assert not b.verify(q); n+=1
print(f'PASS: {n} checks')
