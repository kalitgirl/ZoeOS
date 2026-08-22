import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.evolution_journal_store import EvolutionJournalStore,EvolutionJournalStoreError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def journal(cid,outcome='success',after=.78):
 e={'schema_version':1,'component_version':'1.21.5.5.19.40','record_kind':'zoeos_evolution_outcome_journal_entry','change_id':cid,'component':'Zoe Cognitive Core','from_version':'x','to_version':'y','outcome':outcome,'evidence_quality':1.0,'confidence_before':.7,'confidence_delta':.08 if outcome=='success' else -.15,'confidence_after':after,'tests_run':['behavioral smoke'],'failed_checks':[] if outcome=='success' else ['failed'],'rollback_performed':False,'lesson':'retain verified learning','next_safe_step':'use verified history','learning_signal_ready':True,'safe_for_future_proposal_ranking':True,'journal_only':True,'repository_action_performed':False,'code_modified':False,'project_command_executed':False,'staging_performed':False,'commit_created':False,'push_performed':False,'merge_performed':False,'promotion_performed':False}; e['evolution_journal_fingerprint']=hashlib.sha256(c(e)).hexdigest(); return e
with tempfile.TemporaryDirectory() as td:
 p=Path(td)/'journal.jsonl'; assert EvolutionJournalStore.verify_store(p).ok; r1=EvolutionJournalStore.append(p,journal('a')); r2=EvolutionJournalStore.append(p,journal('b','failure',.55)); assert r1['sequence']==1 and r1['previous_record_hash']==EvolutionJournalStore.GENESIS; assert r2['sequence']==2 and r2['previous_record_hash']==r1['record_hash']; assert [x['change_id'] for x in EvolutionJournalStore.load_verified_entries(p)]==['a','b']
 try: EvolutionJournalStore.append(p,journal('a')); raise AssertionError
 except EvolutionJournalStoreError as e: assert 'duplicate_journal_entry' in str(e)
 lines=p.read_text().splitlines(); x=json.loads(lines[0]); x['entry']['lesson']='tampered'; lines[0]=json.dumps(x,sort_keys=True,separators=(",",":")); p.write_text('\n'.join(lines)+'\n'); v=EvolutionJournalStore.verify_store(p); assert not v.ok and any('journal_fingerprint_mismatch' in y or 'record_hash_mismatch' in y for y in v.reasons)
with tempfile.TemporaryDirectory() as td:
 p=Path(td)/'journal.jsonl'; EvolutionJournalStore.append(p,journal('x')); EvolutionJournalStore.append(p,journal('y')); lines=p.read_text().splitlines(); x=json.loads(lines[1]); x['previous_record_hash']='9'*64; x.pop('record_hash'); x['record_hash']=hashlib.sha256(c(x)).hexdigest(); lines[1]=json.dumps(x,sort_keys=True,separators=(",",":")); p.write_text('\n'.join(lines)+'\n'); v=EvolutionJournalStore.verify_store(p); assert not v.ok and any('previous_record_hash_mismatch' in y for y in v.reasons)
with tempfile.TemporaryDirectory() as td:
 p=Path(td)/'journal.jsonl'; bad=journal('z'); bad['code_modified']=True; bad.pop('evolution_journal_fingerprint'); bad['evolution_journal_fingerprint']=hashlib.sha256(c(bad)).hexdigest()
 try: EvolutionJournalStore.append(p,bad); raise AssertionError
 except EvolutionJournalStoreError as e: assert 'code_modified_must_be_false' in str(e)
print(json.dumps({'empty_store_verifies':'pass','genesis_append':'pass','hash_chain_append':'pass','verified_history_loads':'pass','duplicate_entry_rejected':'pass','journal_tamper_detected':'pass','record_tamper_detected':'pass','chain_break_detected':'pass','unsafe_entry_rejected':'pass'},indent=2))
