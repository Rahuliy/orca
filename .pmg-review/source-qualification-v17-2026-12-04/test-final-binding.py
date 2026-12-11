import hashlib,json,os,types
from pathlib import Path
from unittest.mock import patch
B=Path(__file__).resolve().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v17-2026-12-04');L=types.ModuleType('loader');L.__file__=str(B/'worker-loader.py');exec(compile((B/'worker-loader.py').read_bytes(),L.__file__,'exec'),L.__dict__);binding=hashlib.sha256((B/'WORKER-CONFIG.json').read_bytes()).hexdigest();mods=L.load(binding);C=mods['config'];cases=[]
def check(name,fn):fn();cases.append(dict(name=name,passed=True))
def history():
 x=mods['stage'].verify_history();assert x['paths']==3043 and x['bytes']==45256476 and x['conservativeNewCharge']==115
 snap=mods['stage'].guard(C['futureAllocation']+131072);assert snap['newSinceEntry']>=snap['successor'] and snap['newSinceEntry']+C['futureAllocation']+131072<=2097152
 expected=0
 for root in [P,B]:
  for directory,dirs,files in os.walk(root,followlinks=False):
   for name in files+[n for n in dirs if (Path(directory)/n).is_symlink()]:expected+=(Path(directory)/name).lstat().st_size
 assert expected==snap['successor']
check('final source/config/history graph and complete counted own allocation with future+seal reservation',history)
def graph():
 for name in ['WORKER-CONFIG.json','worker-budget.py','outer-capture.py','worker-loader.py','worker-child.cjs']:
  def reader(path,cap):return b'raise Exception("unverified")' if Path(path).name==name else L.read(path,cap)
  try:L.load(binding,reader);raise AssertionError('unverified graph accepted')
  except ValueError:pass
 for path in [B/'worker-execution-selection.json',Path(C['outerOutput']),Path(C['outerOutput']+'.intent.json'),Path(C['prospectiveCallerOutput']),Path(C['prospectiveCallerOutput']+'.intent.json'),Path(C['environment']['HOME']),Path(C['environment']['TMPDIR'])]:assert not os.path.lexists(path)
 try:L.release();raise AssertionError('native gate opened')
 except FileNotFoundError:pass
check('final graph drift before helpers and every future gate/output/runtime path absent',graph)
def runtime_dir_fault():
 # Exercise the real directory-publication sequence against only a named synthetic anchor.
 root=P/'runtime-ancestry-synthetic';root.mkdir(mode=0o700);old=L.B;L.B=root;cfg=dict(C);cfg['environment']=dict(HOME=str(root/'future-worker-home'),TMPDIR=str(root/'future-worker-tmp'))
 try:
  with patch.object(L.os,'fsync',side_effect=OSError(5,'synthetic parent fsync')):
   try:L.prepare_runtime(cfg);raise AssertionError('failed directory fsync accepted')
   except OSError:pass
  try:L.prepare_runtime(cfg);raise AssertionError('unknown directory preparation replayed')
  except ValueError:pass
 finally:L.B=old
check('owned real runtime-directory fsync failure and crash-visible entry never rearm',runtime_dir_fault)
def outer_binding():
 terminal=dict(state='synthetic-worker-observed',invocationId='final-original',configurationSHA256=binding,reaped=True);blob=json.dumps(terminal).encode();message=dict(invocationId='final-original',configurationSHA256=binding,terminalSHA256=hashlib.sha256(blob).hexdigest());counter=[]
 class Recorder:
  failed=False
  def __init__(self,*args):self.errors=[];counter.append('durable-unknown-fake')
  def save(self,*args):counter.append('terminal-fake')
  def close(self):pass
 def capture(command,recorder,**kw):
  assert counter==['durable-unknown-fake'];assert command['supervisorArgv']==C['innerArgv'];assert command['supervisorEnvironment']==C['callerEnvironment'];return dict(state='captured-direct-exit',observedExit=0,relaunchAllowed=False),dict(stdout=json.dumps(message).encode())
 fake=types.SimpleNamespace(Recorder=Recorder,capture=capture,regular_read=lambda *a:blob,resource_guard=lambda *a:None,error_fields=mods['recorder'].error_fields);outer=types.ModuleType('outer');outer.__dict__.update(CONFIG=C,CONFIG_SHA256=binding,RECORDER=fake);exec(compile((B/'outer-capture.py').read_bytes(),str(B/'outer-capture.py'),'exec'),outer.__dict__)
 attempt=outer.OuterAttempt(P/'not-created-fake','final-original');r=attempt.run(launch=None,pipes=None,clock=None);assert r['state']=='original-caller-and-worker-observed' and counter==['durable-unknown-fake','terminal-fake'];assert attempt.run(launch=None,pipes=None,clock=None)['state']=='unknown';assert outer.OuterAttempt.recover()['state']=='unknown'
check('final coupled literal outer command original inner receipt and captured message linkage with fake capture/persistence',outer_binding)
print(json.dumps(dict(passed=True,count=len(cases),cases=cases,configSHA256=binding,sourcePins=C['sourcePins'],resources=mods['stage'].guard(C['futureAllocation']+131072),scope='Final loader/physical/hash/history/resource checks; fake authoritative capture and recorder; real named synthetic runtime-dir fsync fault. No native process/Worker or future execution marker.')))
