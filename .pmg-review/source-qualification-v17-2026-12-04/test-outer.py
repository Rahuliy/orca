import os,json,types,hashlib
from pathlib import Path
from unittest.mock import patch
B=Path(__file__).resolve().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v17-2026-12-04');code=(B/'worker-loader.py').read_bytes();L=types.ModuleType('loader');L.__file__=str(B/'worker-loader.py');exec(compile(code,L.__file__,'exec'),L.__dict__)
binding=hashlib.sha256((B/'WORKER-CONFIG.json').read_bytes()).hexdigest();mods=L.load(binding);R=mods['recorder'];C=mods['config'];cases=[];mods['stage'].guard(655360)
def check(name,fn):fn();cases.append(dict(name=name,passed=True))
class Rec:
 def __init__(self,path,intent,fail=None):self.failed=False;self.errors=[];self.log=[];self.fail=fail
 def update(self,value):
  self.log.append(json.loads(json.dumps(value)))
  if self.fail=='update':self.failed=True;return False
  return True
 def capture(self,name,value):
  if self.fail=='capture':self.failed=True;return False
  return True
 def save(self,name,value):
  if self.fail=='terminal':raise OSError(5,'synthetic terminal receipt')
 def close(self):pass
class Process:
 pid=43
 def __init__(self):self.done=False;self.waits=0;self.stdout=None;self.stderr=None
 def poll(self):return 0 if self.done else None
 def wait(self,timeout):assert self.done and timeout==0;self.waits+=1;return 0
 def kill(self):raise AssertionError('numeric signal forbidden')
class Pipes:
 def __init__(self,p,payload,mode=None):self.p=p;self.payload=payload;self.sent=False;self.done=False;self.mode=mode
 def read(self,timeout):
  if self.mode=='timeout':return []
  if not self.sent:self.sent=True;return [('stdout',self.payload)]
  self.done=True;self.p.done=True;return [('stdout',None),('stderr',None)]
 def closed(self):return self.done
 def close(self):
  if self.mode=='close':raise OSError(5,'capture close')
def fixture(mode=None,fail=None,real=False):
 cfg=dict(C);inner=P/'worker-v17-synthetic/owned';terminal=(inner/'terminal.json').read_bytes();identity=json.loads(terminal)['invocationId'];cfg['prospectiveCallerOutput']=str(inner)
 value=dict(invocationId=identity,configurationSHA256=binding,terminalSHA256=hashlib.sha256(terminal).hexdigest());payload=json.dumps(value).encode()
 if mode=='wrong':payload=json.dumps(dict(value,invocationId='wrong')).encode()
 if mode=='malformed':payload=b'{'
 if mode=='cap':payload=b'x'*65537
 rec=R if real else types.SimpleNamespace(Recorder=lambda p,i:Rec(p,i,fail),capture=R.capture,regular_read=R.regular_read,resource_guard=lambda *a:None,error_fields=R.error_fields)
 outer=types.ModuleType('outer');outer.__dict__.update(RECORDER=rec,CONFIG=cfg,CONFIG_SHA256=binding);exec(compile((B/'outer-capture.py').read_bytes(),str(B/'outer-capture.py'),'exec'),outer.__dict__)
 obj=outer.OuterAttempt(P/('outer-real-synthetic' if real else 'not-created-fake'),identity);p=Process();count=[0];ticks=[0]
 def launch(argv,**kw):
  assert argv==cfg['innerArgv'] and kw['env']==cfg['callerEnvironment'] and kw['cwd']==cfg['cwd'];count[0]+=1;return p
 def now():ticks[0]+=.1;return ticks[0]
 result=obj.run(launch=launch,pipes=lambda process:Pipes(process,payload,mode),clock=now)
 assert obj.run(launch=lambda *a,**k:(_ for _ in ()).throw(AssertionError('relaunch')),pipes=None,clock=now)['state']=='unknown'
 return result,p,count[0],outer,obj

def positive():
 r,p,c,_,_=fixture(real=True);assert r['state']=='original-caller-and-worker-observed' and r['exitAuthoritative'] and p.waits==1 and c==1
check('real outer publication capture status and terminal linked to original child stdout and receipt, fake created process only',positive)
for mode in ('wrong','malformed','cap','timeout','close'):
 def failure(mode=mode):
  r,p,c,_,_=fixture(mode);assert r['state']=='unknown' and c==1 and r['signalsSent']==0
  if mode=='timeout':assert not r['exitAuthoritative'] and not p.waits
 check(mode+' caller capture holds original attempt without relaunch or signals',failure)
for fail in ('update','capture','terminal'):
 def failure(fail=fail):
  r,p,c,_,_=fixture(fail=fail);assert r['state']=='unknown'
  if fail=='update':assert c==0
 check(fail+' persistence loss never promotes captured exit to success',failure)
def fsync_fault():
 target=P/'outer-publication-fault-synthetic';attempt=mods['outer'].OuterAttempt(target,'synthetic-fsync');calls=[]
 with patch.object(R.os,'fsync',side_effect=OSError(5,'directory-fsync failure')):
  value=attempt.run(launch=lambda *a,**k:calls.append(a),pipes=None,clock=lambda:0)
 assert value['state']=='unknown' and not calls and not target.exists()
check('real owned ancestor fsync failure stops before fake launch',fsync_fault)
def resources():
 g=mods['stage'];root=P/'count-synthetic';root.mkdir(mode=0o700);file=root/'one';file.write_bytes(b'1234567');os.link(file,root/'two');os.symlink('one',root/'three');(root/'directory').mkdir();os.symlink('directory',root/'dir-link')
 assert sum(g.sizes([root]))==7+7+3+9
 real=g.guard(524288);assert real['newSinceEntry']+524288<=2097152 and real['cumulative']+524288+8388608<=67108864
 old=types.ModuleType('old');oldpath=B.parent/'body-parser-archive-v15-2026-12-04/stage-budget.py';exec(compile(oldpath.read_bytes(),str(oldpath),'exec'),old.__dict__)
 try:old.guard(212992);raise AssertionError('old refusal erased')
 except RuntimeError:pass
 checkmap=g.verify_history();assert checkmap['bytes']==45256361
check('complete current guard, hardlink and directory/file symlink path accounting, frozen history and old exact refused guard',resources)
def physical_drift():
 target=C['physicalInputs'][0]['realPath'];real_open=L.os.open
 def denied(path,*args,**kwargs):
  if str(path)==target:raise OSError(1,'synthetic physical read failure')
  return real_open(path,*args,**kwargs)
 with patch.object(L.os,'open',denied):
  try:L.load(binding);raise AssertionError('runtime refusal lost')
  except OSError:pass
check('physical runtime input failure stops before helper execution',physical_drift)
print(json.dumps(dict(passed=True,cases=cases,count=len(cases),configSHA256=binding,outerSHA256=hashlib.sha256((B/'outer-capture.py').read_bytes()).hexdigest(),scope='Real outer algorithm, one owned preallocated receipt directory and publication fault, fake process/pipe/clock; additional capture faults use fake recorder. No native_spawn, native Worker or native pipes invoked; numeric process IDs are fake telemetry only.')))
