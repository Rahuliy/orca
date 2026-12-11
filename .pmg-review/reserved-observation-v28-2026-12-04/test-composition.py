"""Final-source integration: one real private ledger/receipt, fake owned process only."""
import copy,hashlib,json,os,types
from pathlib import Path
B=Path(__file__).absolute().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v28-2026-12-04')
sha=lambda value:hashlib.sha256(value).hexdigest()
def load(name):
 module=types.ModuleType(name);module.__file__=str(B/name);exec(compile((B/name).read_bytes(),str(B/name),'exec'),module.__dict__);return module
inventory=load('coherent-inventory.py');capture=load('reserved-capture.py');observer=load('reserved-observer.py');inventory.guard(49152)
root=P/'fixtures/composed';root.mkdir(mode=0o700);fd=os.open(root.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
store=capture.Capture(root,dict(fixtureOnly=True,identity='composed-fixed-original'),inventory.guard)
baseline=inventory.collect([root],set());publication=root/'owned-child-output';foreign=Path('/fixed-fake-foreign/output');layout=dict(oldReport=Path('/fake/old'),new=[root],oldSource=[],oldNested=[]);clock=[0.0];calls=dict(launch=0,monitor=0,wait=0)
class Process:
 def poll(self):return 0 if clock[0]>=.25 else None
 def wait(self,timeout):assert timeout==0;calls['wait']+=1;return 0
process=Process()
class Pipes:
 def __init__(self):self.pending=[('stdout',b'actual-fake-owned-output'),('stderr',b'fixed-fake-diagnostic')]
 def read(self,timeout):assert timeout==.05;clock[0]+=.25;return [self.pending.pop(0)] if self.pending else []
 def closed(self):return not self.pending
 def close(self):pass
channel=Pipes();observations=[]
def monitor():
 calls['monitor']+=1;entries=inventory.collect([root],set())
 if calls['monitor']==3:entries[foreign]=dict(path=foreign,size=1,kind='regular',device=0,inode=0)
 totals=inventory.classify(entries,[root],set(),layout)
 inventory.registered_admission(entries,set(baseline),{publication:16},[root],set(),16)
 result=inventory.ledger(entries,totals,5375135956);observations.append(result)
def launch(argv,**kwargs):
 assert argv==['fixed-fake-executable'] and kwargs['stdin']==observer.subprocess.DEVNULL
 calls['launch']+=1;assert calls['launch']==1
 assert inventory.registered_admission(baseline,set(baseline),{publication:16},[root],set(),16)
 fd=os.open(publication,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);assert os.write(fd,b'published')==9;os.fsync(fd);os.close(fd);return process
try:
 intent=(root/'intent.json').read_bytes();result,streams=observer.observe(store,launch=launch,pipes=lambda handle:channel if handle is process else None,clock=lambda:clock[0],pause=lambda value:clock.__setitem__(0,clock[0]+value),monitor=monitor,argv=['fixed-fake-executable'],cwd='/fixed',environment={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'})
 assert calls==dict(launch=1,monitor=3,wait=1) and len(observations)==2
 assert observations[1]['cumulative']==observations[0]['cumulative']+9 and observations[1]['projected']==observations[0]['projected']
 assert result['monitorFailure']['diagnostic']['code']=='MEMBERSHIP_OUTSIDE_ROOTS' and result['state']=='original-completion-recorded' and result['effectDisposition']=='HOLD' and result['originalHandleReaped'] and result['captureComplete'] and result['exit']==0
 envelope=json.loads((root/'status.bin').read_bytes().split(b'\n',1)[0]);body=envelope['payload'].encode();assert sha(body)==envelope['sha256'];saved=json.loads(body);assert saved['state']=='unknown' and saved['exitAuthoritative'] and saved['originalHandleReaped'] and saved['monitorFailure']['diagnostic']['pathSHA256']==sha(os.fsencode(foreign))
 before={f.name:sha(f.read_bytes()) for f in root.iterdir()};again,_=observer.observe(store,launch=launch,pipes=lambda h:channel,clock=lambda:clock[0],pause=lambda v:None,monitor=monitor,argv=[],cwd='',environment={});assert again['state']=='unknown' and calls['launch']==1 and before=={f.name:sha(f.read_bytes()) for f in root.iterdir()} and (root/'intent.json').read_bytes()==intent
finally:store.close()
class Memory:
 ready=True;failed=False;used=False
 def __init__(self):self.records=[];self.intent=dict(state='unknown',relaunchAllowed=False)
 def record(self,value):
  if value.get('ownedHandleObtained'):self.failed=True;raise PermissionError(13,'fake after-Popen storage denial')
  self.records.append(copy.deepcopy(value))
 def capture(self,*args):raise AssertionError('failed storage reused')
memory=Memory();clock[0]=0;channel=Pipes();launch_count=[0]
def memory_launch(*args,**kwargs):launch_count[0]+=1;return process
result_memory,stream_memory=observer.observe(memory,launch=memory_launch,pipes=lambda h:channel,clock=lambda:clock[0],pause=lambda v:None,monitor=lambda:None,argv=['fake'],cwd='/fixed',environment={})
assert launch_count[0]==1 and result_memory['exitAuthoritative'] and result_memory['originalHandleReaped'] and result_memory['captureComplete'] and result_memory['state']=='unknown' and not result_memory['persistenceConfirmed'] and memory.intent==dict(state='unknown',relaunchAllowed=False) and all(x['state']=='unknown' for x in memory.records)
class UnboundedError(ValueError):diagnostic={'code':'x'*10000,'step':'x'*10000,'pathSHA256':'bad','inventoryEntries':10000000,'secret':'not-retained'}
safe=observer.fields(UnboundedError(),'M20-fixed');assert len(json.dumps(safe))<256 and 'secret' not in safe['diagnostic'] and set(safe['diagnostic'])=={'code','step','pathSHA256','inventoryEntries'}
resources=inventory.guard();value=dict(passed=3,cases=['composed-single-inventory-register-publication-outside-refusal-reserved-capture','storage-failure-after-Popen-retains-bounded-owned-facts-as-unknown','bounded-fixed-diagnostic-fields'],realFilesystem=['composed private immutable intent, preallocated slots, registered9-byte publication and terminal owned-fact readback'],fake=['process, launch, pipe, clock, poll, wait, error injection'],sourceHashes={name:sha((B/name).read_bytes()) for name in ['coherent-inventory.py','reserved-capture.py','reserved-observer.py','test-composition.py']},composedResult=result,storageAfterLaunchResult=result_memory,resources=resources,noNativeChildOrHTTP=True,historicalCause='unknown; original offending paths absent')
data=json.dumps(value,sort_keys=True,separators=(',',':')).encode()+b'\n';inventory.guard(len(data));fd=os.open(P/'COMPOSED-TESTS.json',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
try:
 at=0
 while at<len(data):n=os.write(fd,data[at:]);assert n>0;at+=n
 os.fsync(fd);assert os.pread(fd,len(data)+1,0)==data
finally:os.close(fd)
fd=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
print(json.dumps(dict(passed=3,resources=inventory.guard())))
