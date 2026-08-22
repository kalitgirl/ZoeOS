import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.restart_safe_authorization_bound_writer import RestartSafeAuthorizationBoundWriter,RestartSafeAuthorizationBoundWriterError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def state(tag='ok'):
    s={'schema_version':1,'stable_lineage':[{'tag':tag}],'failed_learning':[],'held_candidates':[]}
    s['state_fingerprint']=hashlib.sha256(c(s)).hexdigest(); return s

def auth(s=None):
    s=s or state()
    a={'schema_version':1,'component_version':'1.21.5.5.19','authorization_kind':'restart_safe_extension_bound_history_append',
       'history_extension_fingerprint':'a'*64,'authorization_gate_fingerprint':'b'*64,
       'consumption_ledger_fingerprint':'c'*64,'ledger_artifact_sha256':'d'*64,
       'requested_generation':3,'current_latest_generation':2,'state_fingerprint':s['state_fingerprint'],
       'authorization_identity_fingerprint':'e'*64,'persisted_replay_protection_verified':True,
       'authorization_is_unconsumed':True,'single_append_scope':True,'writer_revalidation_required':True,
       'file_mutation_performed':False,'repository_action_performed':False,'promotion_performed':False}
    a['restart_safe_append_authorization_fingerprint']=hashlib.sha256(c(a)).hexdigest(); return a

w=RestartSafeAuthorizationBoundWriter(); s=state(); a=auth(s)
with tempfile.TemporaryDirectory() as td:
    receipt=w.write(s,a,Path(td)/'history',generation=3,component_version='1.21.5.5.20')
    assert w.verify_receipt(receipt).ok
    target=Path(receipt['state_path']); assert target.exists()
    assert hashlib.sha256(target.read_bytes()).hexdigest()==receipt['state_sha256']
    parsed=json.loads(target.read_text())
    assert parsed['restart_safe_append_authorization_fingerprint']==a['restart_safe_append_authorization_fingerprint']
    assert parsed['source_state_fingerprint']==s['state_fingerprint']
    assert not list(target.parent.glob('*.tmp'))

with tempfile.TemporaryDirectory() as td:
    try: w.write(s,a,Path(td)/'history',generation=4,component_version='1.21.5.5.20'); raise AssertionError
    except RestartSafeAuthorizationBoundWriterError as e: assert 'authorization_generation_mismatch' in str(e)

other=state('other')
with tempfile.TemporaryDirectory() as td:
    try: w.write(other,a,Path(td)/'history',generation=3,component_version='1.21.5.5.20'); raise AssertionError
    except RestartSafeAuthorizationBoundWriterError as e: assert 'authorization_state_fingerprint_mismatch' in str(e)

bad=auth(s); bad['authorization_is_unconsumed']=False
with tempfile.TemporaryDirectory() as td:
    try: w.write(s,bad,Path(td)/'history',generation=3,component_version='1.21.5.5.20'); raise AssertionError
    except RestartSafeAuthorizationBoundWriterError as e:
        assert 'restart_safe_append_authorization_fingerprint_mismatch' in str(e) or 'authorization_is_unconsumed_required' in str(e)

bad=auth(s); bad['authorization_kind']='extension_bound_history_append'; bad.pop('restart_safe_append_authorization_fingerprint'); bad['restart_safe_append_authorization_fingerprint']=hashlib.sha256(c(bad)).hexdigest()
with tempfile.TemporaryDirectory() as td:
    try: w.write(s,bad,Path(td)/'history',generation=3,component_version='1.21.5.5.20'); raise AssertionError
    except RestartSafeAuthorizationBoundWriterError as e: assert 'authorization_kind_mismatch' in str(e)

with tempfile.TemporaryDirectory() as td:
    root=Path(td)/'history'
    w.write(s,a,root,generation=3,component_version='1.21.5.5.20')
    try: w.write(s,a,root,generation=3,component_version='1.21.5.5.20'); raise AssertionError
    except RestartSafeAuthorizationBoundWriterError as e: assert 'generation_already_exists' in str(e)

with tempfile.TemporaryDirectory() as td:
    try: w.write(s,a,Path(td)/'zoeos_integration',generation=3,component_version='1.21.5.5.20'); raise AssertionError
    except RestartSafeAuthorizationBoundWriterError as e: assert 'history_root_must_be_dedicated' in str(e)

changed=dict(receipt); changed['promotion_performed']=True
assert 'restart_safe_writer_receipt_fingerprint_mismatch' in w.verify_receipt(changed).reasons
false=dict(receipt); false['promotion_performed']=True; false.pop('restart_safe_writer_receipt_fingerprint'); false['restart_safe_writer_receipt_fingerprint']=hashlib.sha256(c(false)).hexdigest()
assert 'promotion_performed_must_be_false' in w.verify_receipt(false).reasons

print(json.dumps({
'restart_safe_authorization_required_at_write_boundary':'pass',
'atomic_write_and_checksum_readback_verified':'pass',
'generation_substitution_rejected':'pass',
'state_substitution_rejected':'pass',
'tampered_or_wrong_authorization_rejected':'pass',
'write_boundary_replay_rejected':'pass',
'unsafe_destination_rejected':'pass',
'receipt_tamper_detected':'pass',
'false_promotion_claim_rejected':'pass'},indent=2))
