import json,types,hashlib,os
from pathlib import Path
from unittest.mock import patch
P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v21-2026-12-04');B=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action/.pmg-review/metadata-ingress-v21-2026-12-04');C=types.ModuleType('caller');C.__file__=str(B/'real-caller.py');exec(compile((B/'real-caller.py').read_bytes(),C.__file__,'exec'),C.__dict__);E=types.ModuleType('entry');E.__file__=str(B/'ingress.py');exec(compile((B/'ingress.py').read_bytes(),E.__file__,'exec'),E.__dict__);E.guard(65536,True);root=P/'caller-synthetic-3';root.mkdir(mode=0o700);cases=[]
def check(n,f):f();cases.append(dict(name=n,passed=True))
class FakeRecorder:
 def __init__(self,mode=None):self.failed=False;self.frames=[];self.records=[];self.mode=mode
 def record(self,v):
  self.records.append(json.loads(json.dumps(v)))
  if self.mode=='record':self.failed=True;raise OSError(5,'synthetic status')
 def capture(self,n,v):
  if self.mode=='capture':self.failed=True;raise OSError(5,'synthetic stream')
class Process:
 pid=42
 def __init__(self,live=False):self.live=live;self.waits=0;self.stdout=None;self.stderr=None
 def poll(self):return None if self.live else 1
 def wait(self,timeout):assert not self.live and timeout==0;self.waits+=1;return 1
 def kill(self):raise AssertionError('unowned/numeric signal forbidden')
class Channel:
 def __init__(self,p,chunks,mode=None):self.p=p;self.chunks=list(chunks);self.done=False;self.mode=mode
 def read(self,t):
  if self.mode=='timeout':return []
  if self.mode=='read':raise OSError(5,'synthetic pipe')
  if self.chunks:return [self.chunks.pop(0)]
  self.done=True;return []
 def closed(self):return self.done
 def close(self):
  if self.mode=='close':raise OSError(5,'synthetic close')
def run(rec=None,mode=None):
 rec=rec or FakeRecorder();p=Process(mode=='timeout');tick=[0];calls=[]
 def now():tick[0]+=.1;return tick[0]
 def launch(argv,**kw):
  assert rec.records[-1]['phase']=='pre-Popen' if isinstance(rec,FakeRecorder) else True
  assert argv==C.ARGV and kw['cwd']==str(B) and kw['env']==C.ENV and kw['stdin']==C.subprocess.DEVNULL;calls.append(1);return p
 chunks=[('stdout',b'{"state":"unknown"}\n'),('stderr',b'')]
 if mode=='cap':chunks=[('stdout',b'x'*16385)]
 result,streams=C.observe(rec,launch=launch,pipes=lambda process:Channel(process,chunks,mode),clock=now,guard=lambda:None)
 return result,streams,p,calls,rec

def durable():
 p=root/'owned';p.mkdir(mode=0o700);rec=C.Recorder(p,{'originalInvocation':C.ORIGINAL},lambda extra=0:E.guard(extra,True))
 try:
  result,streams,process,calls,_=run(rec);assert result['state']=='captured-original-exit' and process.waits==1 and len(calls)==1
  envelope=json.loads((p/'caller.status.bin').read_bytes().split(b'\n',1)[0]);value=json.loads(envelope['payload']);assert hashlib.sha256(envelope['payload'].encode()).hexdigest()==envelope['sha256'] and value['phase']=='observed-before-validation' and value['exitAuthoritative']
  assert (p/'caller.capture.bin').read_bytes()[:rec.offset]==bytes(streams['stdout'])
  validation=C.validate(result,streams,'synthetic-only');assert validation['state']=='HOLD'
  try:C.Recorder(p,{'originalInvocation':C.ORIGINAL},lambda *a:None);raise AssertionError('relaunch from visible status')
  except FileExistsError:pass
 finally:rec.close()
check('real exclusive intent/capture/status fsync readback before child JSON validation, original exit and replay refusal',durable)
for mode in ['cap','timeout','read','close']:
 def failure(mode=mode):
  r,s,p,c,rec=run(mode=mode);assert r['state']=='unknown' and c==[1] and r['signalsSent']==0
  if mode=='timeout':assert not r['originalHandleReaped'] and r['exit'] is None
  else:assert r['exit']==1 and r['originalHandleReaped']
 check(mode+' preserves observations and unknown without signal/relaunch',failure)
for mode in ['record','capture']:
 def failed_store(mode=mode):
  r,s,p,c,rec=run(rec=FakeRecorder(mode));assert r['state']=='unknown'
  if mode=='record':assert not c
  else:assert c==[1] and r['exit']==1 and r['originalHandleReaped']
 check(mode+' persistence failure cannot start or promote unknown',failed_store)
def publication_failure():
 p=root/'intent-fsync-fault';p.mkdir(mode=0o700)
 with patch.object(C.os,'fsync',side_effect=OSError(5,'synthetic ancestry fsync')):
  try:C.Recorder(p,{'originalInvocation':C.ORIGINAL},lambda *a:None);raise AssertionError('fsync failure admitted')
  except OSError:pass
 assert not (p/'caller.intent.json').exists()
check('owned ancestry fsync failure happens before intent or any fake launch',publication_failure)
def preflight():
 command=(P/'CALLER-COMMAND.json').read_bytes();entry=C.read(B/'ingress.py',65536);config=C.read(P/'CONFIG.json',16384);review=dict(approved=True,reviewer='synthetic-independent-only',selection=C.SELECTION,originalInvocation=C.ORIGINAL,callerSHA256=C.sha(C.read(B/'real-caller.py',32768)),commandSHA256=C.sha(command));gate=dict(approved=True,executionSelected=True,reviewer='synthetic-independent-only',selection=C.SELECTION,originalInvocation=C.ORIGINAL,entrySHA256=C.ENTRY_SHA,configSHA256=C.CONFIG_SHA);original=C.read
 def reader(path,cap):
  if Path(path)==P/'caller-independent-review.json':return json.dumps(review).encode()
  if Path(path)==P/'execution-selection.json':return json.dumps(gate).encode()
  return original(path,cap)
 with patch.object(C,'read',reader):
  cfg,gsha,guard=C.preflight();assert cfg['originalInvocation']==C.ORIGINAL and gsha==C.sha(json.dumps(gate).encode())
  review['callerSHA256']='wrong'
  try:C.preflight();raise AssertionError('unreviewed caller accepted')
  except ValueError:pass
 assert not (P/'execution-selection.json').exists() and not (P/'caller.intent.json').exists()
check('final literal/source/history/runtime/UID contract with fake review/gate reader only; source drift refuses',preflight)
print(json.dumps(dict(passed=True,count=len(cases),cases=cases,callerSHA256=hashlib.sha256((B/'real-caller.py').read_bytes()).hexdigest(),commandSHA256=hashlib.sha256((P/'CALLER-COMMAND.json').read_bytes()).hexdigest(),scope='New durable caller/publication/capture with fake original processes/pipes/clock and one real owned preallocated filesystem store; no SDK entry, HTTP or native Worker launched; fake authorities exist in reader memory only.')))
