"""Tiny prelaunch clock splice; process, receipt and monitor effects are fake."""
import copy,hashlib,json,os,types
from pathlib import Path
B=Path(__file__).absolute().parent;OLD=B.parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v28-2026-12-04/deadline-correction');sha=lambda data:hashlib.sha256(data).hexdigest()
def load(path):
 module=types.ModuleType('source_only');module.__file__=str(path);exec(compile(path.read_bytes(),str(path),'exec'),module.__dict__);return module
new=load(B/'reserved-observer.py');old=load(OLD/'reserved-observer.py');inventory=load(OLD/'coherent-inventory.py');inventory.guard(8192)
class Store:
 ready=True;failed=False;used=False
 def __init__(self,clock,advance):self.clock=clock;self.advance=advance;self.records=[];self.data=bytearray();self.intent={'state':'unknown','relaunchAllowed':False}
 def record(self,value):
  if not self.records:self.clock[0]+=self.advance
  self.records.append(copy.deepcopy(value))
 def capture(self,name,value):assert len(self.data)+len(value)<=16384;self.data.extend(value)
def fixture(module,monitor_time=0,persist_time=0,after_launch_failure=False):
 clock=[0.0];calls={'launch':0,'monitor':0,'wait':0};store=Store(clock,persist_time)
 class Process:
  def poll(self):return 0
  def wait(self,timeout):assert timeout==0;calls['wait']+=1;return 0
 process=Process()
 class Pipes:
  pending=True
  def read(self,timeout):assert timeout==.05;clock[0]+=.05;self.pending=False;return [('stdout',b'fixed-fake-owned-output')]
  def closed(self):return not self.pending
  def close(self):pass
 channel=Pipes()
 def monitor():
  calls['monitor']+=1
  if calls['monitor']==1:clock[0]+=monitor_time
  elif after_launch_failure:raise PermissionError(13,'injected monitor refusal')
 def launch(argv,**kwargs):
  calls['launch']+=1;assert calls['launch']==1 and kwargs['stdin']==module.subprocess.DEVNULL and kwargs['stdout']==module.subprocess.PIPE and kwargs['stderr']==module.subprocess.PIPE;return process
 result,streams=module.observe(store,launch=launch,pipes=lambda handle:channel if handle is process else None,clock=lambda:clock[0],pause=lambda v:None,monitor=monitor,argv=['fixed-fake-only'],cwd='/fixed',environment={})
 saved=copy.deepcopy(store.records);again,_=module.observe(store,launch=launch,pipes=lambda h:channel,clock=lambda:clock[0],pause=lambda v:None,monitor=monitor,argv=[],cwd='',environment={})
 assert again['state']=='unknown' and saved==store.records and calls['launch']<=1 and store.used and store.intent=={'state':'unknown','relaunchAllowed':False}
 return result,streams,store,calls
cases=[]
for name,monitor_time,persist_time in [('monitor-exact20',20,0),('monitor-past20',21,0),('persistence-exact20',0,20),('combined-monitor19-persistence1',19,1),('persistence-past20',0,21)]:
 result,streams,store,calls=fixture(new,monitor_time,persist_time)
 assert calls['launch']==0 and result['state']=='unknown' and result['exit'] is None and not result['originalHandleReaped'] and result['admissionFailure']==dict(step='M15-prelaunch-deadline',code='OBSERVATION_WINDOW_EXPIRED') and not result['monitorAdmission']
 assert all(record['state']=='unknown' for record in store.records) and sum(map(len,streams.values()))==0 and store.records[-1]['admissionFailure']==result['admissionFailure']
 cases.append(dict(name=name,passed=True,launches=0,claimConsumed=store.used))
for monitor_time in [0,19]:
 result,streams,store,calls=fixture(new,monitor_time,0,True)
 assert calls['launch']==calls['wait']==1 and result['state']=='original-completion-recorded' and result['effectDisposition']=='HOLD' and result['exitAuthoritative'] and result['originalHandleReaped'] and result['captureComplete'] and bytes(streams['stdout'])==b'fixed-fake-owned-output' and result['elapsedSeconds']<20
 assert store.records[-1]['state']=='unknown' and store.records[-1]['exitAuthoritative'] and store.records[-1]['originalHandleReaped']
 cases.append(dict(name='existing-original-monitor-failure-after-admission-'+str(monitor_time),passed=True,launches=1,waits=1))
before=(OLD/'reserved-observer.py').read_bytes();after=(B/'reserved-observer.py').read_bytes();needle=b"  step='P10-original-launch';process=launch(";replacement=b"  step='M15-prelaunch-deadline'\n  if clock()-started>=20:\n   result.update(monitorAdmission=False,admissionFailure=dict(step=step,code='OBSERVATION_WINDOW_EXPIRED'))\n   return result,streams\n  step='P10-original-launch';process=launch(";assert before.count(needle)==1 and before.replace(needle,replacement)==after
cases.append(dict(name='exact-single-prelaunch-source-splice',passed=True))
negative,_,_,negative_calls=fixture(old,20,0)
assert negative_calls['launch']==1
control=dict(name='frozen-observer-prelaunch20-fake-regression',passed=False,expectedLaunches=0,actualLaunches=negative_calls['launch'],expectedFailureReproduced=True,sourceSHA256=sha(before),scope='Fake process/clock only, not a historical invocation or native effect',result=negative)
output=dict(passed=len(cases),cases=cases,retainedExpectedFailedControl=control,sourceHashes={'oldObserver':sha(before),'successorObserver':sha(after),'test':sha(Path(__file__).read_bytes())},scope='Fake monitor/process/pipe/receipt/clock only; no SDK child, HTTP or original invocation',nativePrerequisite='Exact bounded monitor/read/persistence/launch callbacks still need native qualification; a synchronous blocking callback is not interrupted by the loop',resources=inventory.guard())
data=json.dumps(output,sort_keys=True,separators=(',',':')).encode()+b'\n';inventory.guard(len(data));assert len(data)<=8192;fd=os.open(P/'TEST-RESULTS.json',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
try:
 at=0
 while at<len(data):n=os.write(fd,data[at:]);assert n>0;at+=n
 os.fsync(fd);assert os.pread(fd,len(data)+1,0)==data
finally:os.close(fd)
fd=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
print(json.dumps(dict(passed=len(cases),expectedOldFailedControl=control['actualLaunches'],resultBytes=len(data),resource=inventory.guard())))
