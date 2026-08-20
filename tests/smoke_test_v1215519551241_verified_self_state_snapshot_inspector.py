import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.verified_self_state_snapshot_inspector import VerifiedSelfStateSnapshotInspector,VerifiedSelfStateSnapshotInspectorError
def run(repo,*args):
 p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True); assert p.returncode==0,(args,p.stderr); return p.stdout.strip()
def init_repo(branch="agent/evolution-safe-step"):
 td=tempfile.TemporaryDirectory(); repo=Path(td.name); run(repo,"init");run(repo,"config","user.name","Test User");run(repo,"config","user.email","test@example.invalid");run(repo,"checkout","-b",branch);(repo/"README.md").write_text("base\n");run(repo,"add","README.md");run(repo,"commit","-m","base");run(repo,"remote","add","origin","https://example.invalid/kalitgirl/ZoeOS.git");return td,repo
g=VerifiedSelfStateSnapshotInspector()
td,repo=init_repo()
try:
 s=g.inspect(repo,component_version="1.21.5.5.19.55.12.4.1");assert g.verify(s).ok and s["clean_repository"] and not s["protected_branch"] and s["remotes"]["origin"]=="https://example.invalid/kalitgirl/ZoeOS.git"
finally: td.cleanup()
td,repo=init_repo("main")
try: s=g.inspect(repo,component_version="1.21.5.5.19.55.12.4.1");assert s["protected_branch"] and "non-protected evolution branch" in s["next_safe_step"]
finally: td.cleanup()
for mode in ("tracked","untracked","staged"):
 td,repo=init_repo()
 try:
  if mode=="tracked": (repo/"README.md").write_text("drift\n")
  elif mode=="untracked": (repo/"extra.txt").write_text("extra\n")
  else: (repo/"staged.txt").write_text("staged\n");run(repo,"add","staged.txt")
  s=g.inspect(repo,component_version="1.21.5.5.19.55.12.4.1");assert not s["clean_repository"]
  if mode=="tracked": assert s["tracked_dirty_paths"]==["README.md"]
  if mode=="untracked": assert s["untracked_paths"]==["extra.txt"]
  if mode=="staged": assert s["staged_paths"]==["staged.txt"]
 finally: td.cleanup()
td,repo=init_repo()
try:
 a=g.inspect(repo,component_version="1.21.5.5.19.55.12.4.1");b=g.inspect(repo,component_version="1.21.5.5.19.55.12.4.1");assert a["self_state_fingerprint"]==b["self_state_fingerprint"]
finally: td.cleanup()
with tempfile.TemporaryDirectory() as td:
 try: g.inspect(td,component_version="1.21.5.5.19.55.12.4.1");raise AssertionError
 except VerifiedSelfStateSnapshotInspectorError as e: assert "git_repository_required" in str(e)
td,repo=init_repo()
try: s=g.inspect(repo,component_version="1.21.5.5.19.55.12.4.1")
finally: td.cleanup()
changed=dict(s);changed["current_branch"]="tampered";assert "self_state_fingerprint_mismatch" in g.verify(changed).reasons
false=dict(s);false["repository_action_performed"]=True;false.pop("self_state_fingerprint");false["self_state_fingerprint"]=hashlib.sha256(json.dumps(false,sort_keys=True,separators=(",",":")).encode()).hexdigest();assert "repository_action_performed_must_be_false" in g.verify(false).reasons
print(json.dumps({"clean_nonprotected_repository_snapshotted":"pass","protected_branch_detected":"pass","tracked_drift_classified":"pass","untracked_state_classified":"pass","staged_state_classified":"pass","deterministic_snapshot":"pass","non_git_repository_rejected":"pass","snapshot_tamper_detected":"pass","false_repository_action_claim_rejected":"pass"},indent=2))
