"""Fake processes/clock/pipes only; owned receipt filesystem is real and bounded."""
import copy,hashlib,json,os,types,unittest.mock
from pathlib import Path
B=Path(__file__).absolute().parent;R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v28-2026-12-04'
sha=lambda data:hashlib.sha256(data).hexdigest()
def load(name):
 module=types.ModuleType(name);module.__file__=str(B/name);exec(compile((B/name).read_bytes(),str(B/name),'exec'),module.__dict__);return module
inventory=load('coherent-inventory.py');capture=load('reserved-capture.py');observer=load('reserved-observer.py');results=[]
inventory.guard(131072)
def case(name,fn):fn();results.append(dict(name=name,passed=True))
def held(fn,code):
 try:fn()
 except inventory.Hold as error:assert error.diagnostic['code']==code and len(json.dumps(error.diagnostic))<512
 else:raise AssertionError(code)
def private(path):
 inventory.guard(0);path.mkdir(mode=0o700);fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
fixtures=P/'fixtures';private(fixtures)
publication=fixtures/'publication';private(publication)
existing=publication/'existing';existing.write_bytes(b'old');published=publication/'published';allowed=[publication];layout=dict(oldReport=Path('/fake/old-report'),new=[publication],oldSource=[],oldNested=[])
def interleaving():
 first=inventory.collect(allowed,set());baseline=set(first);inventory.registered_admission(first,baseline,{published:16},allowed,set(),16)
 assert len(b'new-owned')<=16;published.write_bytes(b'new-owned')
 second=inventory.collect(allowed,set());old_global=set(first);old_stage=set(second)
 assert not old_stage<=old_global
 old_source=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action/.pmg-review/express-metadata-accounting-v27-2026-12-04/stage-budget.py');old=types.ModuleType('frozen_guard');exec(compile(old_source.read_bytes(),str(old_source),'exec'),old.__dict__)
 try:old._ledger(old_global,old_stage,old_stage,{p:v['size'] for p,v in second.items()},5375135956)
 except ValueError as error:assert str(error)=='RESOURCE_ROOT_MEMBERSHIP'
 else:raise AssertionError('two-pass hypothesis did not reproduce')
 before=inventory.ledger(first,inventory.classify(first,allowed,set(),layout),5375135956);after=inventory.ledger(second,inventory.classify(second,allowed,set(),layout),5375135956)
 assert after['cumulative']==before['cumulative']+9 and after['remaining']['v28']==before['remaining']['v28']-9 and after['projected']==before['projected']
 assert inventory.registered_admission(second,baseline,{published:16},allowed,set(),16)
case('deterministic-interleaving-reproduces-old-invariant-not-historical-cause',interleaving)
def outside():
 path=Path('/fake/outside/file');entry={path:dict(path=path,size=1)};held(lambda:inventory.classify(entry,allowed,set(),layout),'MEMBERSHIP_OUTSIDE_ROOTS')
 held(lambda:inventory.registered_admission({},set(),{path:1},allowed,set(),1),'MEMBERSHIP_OUTSIDE_ROOTS')
case('genuine-outside-membership-holds-with-fixed-path-digest',outside)
case('unknown-publication-holds',lambda:held(lambda:inventory.registered_admission(inventory.collect(allowed,set()),{existing},{},allowed,set(),0),'UNREGISTERED_PUBLICATION'))
case('unreserved-write-cap-holds',lambda:held(lambda:inventory.registered_admission({},set(),{published:17},allowed,set(),16),'UNRESERVED_WRITE_CAP'))
case('registered-file-overrun-holds',lambda:held(lambda:inventory.registered_admission(inventory.collect(allowed,set()),{existing},{published:8},allowed,set(),8),'REGISTERED_FILE_CAP'))
def hardlink_symlink():
 link=publication/'hardlink';os.link(existing,link);symbol=publication/'directory-link';symbol.symlink_to('/unread/foreign-target',target_is_directory=True)
 rows=inventory.collect(allowed+[publication],set());assert len(rows)==4 and rows[link]['inode']==rows[existing]['inode'] and sum(x['size'] for x in rows.values())==3+9+3+len(os.fsencode('/unread/foreign-target'))
case('one-path-charge-overlap-hardlink-names-and-directory-symlink-payload',hardlink_symlink)
class Clock:
 def __init__(self):self.value=0
 def __call__(self):return self.value
 def pause(self,seconds):self.value+=seconds
class Process:
 def __init__(self,clock,live=False,denied=False):self.clock=clock;self.live=live;self.denied=denied;self.waits=0
 def poll(self):return None if self.live or self.clock()<.2 else 0
 def wait(self,timeout):
  assert timeout==0;self.waits+=1
  if self.denied:raise PermissionError(13,'fake owned wait denial')
  assert self.poll()==0;return 0
class Pipes:
 def __init__(self,clock,chunks,forever=False,fault=False):self.clock=clock;self.chunks=list(chunks);self.forever=forever;self.fault=fault;self.closed_called=False
 def read(self,timeout):
  assert timeout==.05;self.clock.pause(.25)
  if self.fault and not self.chunks:raise OSError(5,'fake pipe error')
  return [self.chunks.pop(0)] if self.chunks else []
 def closed(self):return not self.chunks and not self.forever and not self.fault
 def close(self):self.closed_called=True
class Memory:
 def __init__(self):self.ready=True;self.failed=False;self.used=False;self.records=[];self.data=bytearray();self.fail_terminal=False
 def record(self,value):
  if self.fail_terminal and value.get('step')=='P70-owned-observation-terminal':self.failed=True;raise PermissionError(13,'fake status denial')
  self.records.append(copy.deepcopy(value))
 def capture(self,name,value):assert len(self.data)+len(value)<=16384;self.data.extend(value)
def run(store=None,monitor_at=None,chunks=None,live=False,denied=False,forever=False,pipefault=False):
 store=store or Memory();clock=Clock();process=Process(clock,live,denied);channel=Pipes(clock,[('stdout',b'out'),('stderr',b'err')] if chunks is None else chunks,forever,pipefault);counts=dict(launch=0,monitor=0)
 def launch(argv,**kwargs):
  assert argv==['fixed-fake-executable'] and kwargs['cwd']=='/fixed-owned-cwd' and kwargs['env']=={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'} and kwargs['stdin']==observer.subprocess.DEVNULL and kwargs['stdout']==observer.subprocess.PIPE and kwargs['stderr']==observer.subprocess.PIPE
  counts['launch']+=1;return process
 def monitor():
  counts['monitor']+=1
  if counts['monitor']==monitor_at:raise inventory.Hold('MEMBERSHIP_OUTSIDE_ROOTS','I30-test',Path('/fixed-fake-foreign'),2)
 result,streams=observer.observe(store,launch=launch,pipes=lambda handle:channel if handle is process else (_ for _ in ()).throw(AssertionError('wrong original')),clock=clock,pause=clock.pause,monitor=monitor,argv=['fixed-fake-executable'],cwd='/fixed-owned-cwd',environment={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'})
 before=copy.deepcopy(getattr(store,'records',None));again,_=observer.observe(store,launch=launch,pipes=lambda handle:channel,clock=clock,pause=clock.pause,monitor=monitor,argv=[],cwd='',environment={})
 assert counts['launch']<=1 and again['state']=='unknown' and getattr(store,'records',None)==before
 return result,streams,store,counts,process
for point in [1,2,3,4]:
 def refusal(point=point):
  result,streams,store,count,process=run(monitor_at=point)
  assert result['effectDisposition']=='HOLD' and result['monitorAdmission'] is False and result['relaunchAllowed'] is False and result['signalsSent']==0
  if point==1:assert count['launch']==0 and result['exit'] is None
  else:
   assert count['launch']==1 and result['state']=='original-completion-recorded' and result['exit']==0 and result['originalHandleReaped'] and result['captureComplete'] and bytes(streams['stdout'])==b'out' and bytes(streams['stderr'])==b'err'
   assert store.records[-1]['exitAuthoritative'] and store.records[-1]['originalHandleReaped'] and store.records[-1]['state']=='unknown'
 case('monitor-refusal-at-step-'+str(point)+'-does-not-erase-original',refusal)
def normal():
 result,streams,store,count,p=run();assert result['state']=='original-completion-recorded' and result['persistenceConfirmed'] and count['launch']==1 and p.waits==1
 assert all(row['state']=='unknown' for row in store.records)
case('bounded-completion-does-not-publish-effect-success-or-relaunch',normal)
def flood():
 result,streams,store,count,p=run(chunks=[('stdout',b'a'*8192),('stderr',b'b'*8193)])
 assert result['state']=='unknown' and result['seenBytes']==16385 and sum(map(len,streams.values()))==8192 and result['exitAuthoritative'] and result['originalHandleReaped'] and len(store.data)==8192
case('flood-preserves-bounded-prior-stream-and-original-wait',flood)
def deadline():
 result,streams,store,count,p=run(chunks=[],live=True,forever=True)
 assert result['state']=='unknown' and not result['originalHandleReaped'] and result['exit'] is None and result['elapsedSeconds']==20 and count['launch']==1
case('deadline-explicit-unknown-no-pid-signal-or-relaunch',deadline)
def denial():
 result,streams,store,count,p=run(denied=True)
 assert result['state']=='unknown' and result['exit']==0 and not result['originalHandleReaped'] and any(x.get('errno')==13 for x in result['errors'])
case('denied-original-handle-wait-never-guesses-retirement',denial)
def storage():
 store=Memory();store.fail_terminal=True;result,streams,store,count,p=run(store)
 assert result['state']=='unknown' and not result['persistenceConfirmed'] and result['exitAuthoritative'] and result['originalHandleReaped'] and all(x['state']=='unknown' for x in store.records)
case('terminal-storage-failure-keeps-owned-facts-and-unknown-intent',storage)
def pipe_failure():
 result,streams,store,count,p=run(chunks=[('stdout',b'partial')],pipefault=True)
 assert result['state']=='unknown' and bytes(streams['stdout'])==b'partial' and result['originalHandleReaped']
case('pipe-error-keeps-partial-and-original-reaping',pipe_failure)
real=[]
for mode in ['monitor','status-fsync','capture-write']:
 def filesystem(mode=mode):
  root=fixtures/('receipt-'+mode);private(root);admissions=[]
  def admission(size):admissions.append(size);inventory.guard(size)
  store=capture.Capture(root,dict(fixtureOnly=True,identity='fixed-'+mode),admission);intent=(root/'intent.json').read_bytes();original_fsync=capture.os.fsync;original_pwrite=capture.os.pwrite
  try:
   if mode=='status-fsync':
    def fsync(fd):
     if fd==store.fds['status.bin'] and store.used:raise PermissionError(13,'fake persistence denial')
     return original_fsync(fd)
    with unittest.mock.patch.object(capture.os,'fsync',side_effect=fsync):result,streams,_,count,p=run(store)
    assert count['launch']==0 and result['state']=='unknown' and not result['persistenceConfirmed']
   elif mode=='capture-write':
    def pwrite(fd,data,offset):return 0 if fd==store.fds['capture.bin'] else original_pwrite(fd,data,offset)
    with unittest.mock.patch.object(capture.os,'pwrite',side_effect=pwrite):result,streams,_,count,p=run(store)
    assert count['launch']==1 and result['state']=='unknown' and result['originalHandleReaped'] and bytes(streams['stdout'])==b'out'
   else:
    result,streams,_,count,p=run(store,monitor_at=2);assert result['state']=='original-completion-recorded' and result['originalHandleReaped'] and result['effectDisposition']=='HOLD'
    envelope=json.loads((root/'status.bin').read_bytes().split(b'\n',1)[0]);payload=envelope['payload'].encode();assert sha(payload)==envelope['sha256'];last=json.loads(payload);assert last['state']=='unknown' and last['exit']==0 and last['exitAuthoritative'] and last['originalHandleReaped']
   assert admissions==[28672] and (root/'intent.json').read_bytes()==intent and capture.recover(root)==dict(state='unknown',relaunchAllowed=False)
  finally:store.close()
  before={p.name:sha(p.read_bytes()) for p in root.iterdir()}
  try:capture.Capture(root,dict(fixtureOnly=True),lambda size:None)
  except FileExistsError:pass
  else:raise AssertionError('restart rearmed')
  assert before=={p.name:sha(p.read_bytes()) for p in root.iterdir()};real.append(dict(mode=mode,files=before))
 case('real-owned-fs-'+mode+'-reserved-persistence-no-monitor-reentry',filesystem)
def early_failure():
 root=fixtures/'early-fsync';private(root);original=capture.os.fsync
 def fsync(fd):
  if __import__('stat').S_ISREG(os.fstat(fd).st_mode):raise PermissionError(13,'fake intent fsync')
  return original(fd)
 with unittest.mock.patch.object(capture.os,'fsync',side_effect=fsync):
  try:capture.Capture(root,dict(fixtureOnly=True),lambda size:None)
  except PermissionError:pass
  else:raise AssertionError('early storage admitted')
 assert (root/'intent.json').exists() and not (root/'status.bin').exists() and capture.recover(root)['state']=='unknown'
case('pre-effect-intent-fsync-failure-zero-process-effects',early_failure)
resources=inventory.guard();assert resources['coordinationFiles']==30 and resources['coordinationBytes']==145627 and resources['projected']==64319172 and resources['totals']['oldSource']==742829 and resources['totals']['core']==66055 and resources['totals']['static']==0
output=dict(passed=len(results),cases=results,realFilesystem=real,scope='All process/HTTP/clock/pipe/wait behavior fake; source-free filesystem publication and fixed receipt files real; old race reproduced only in deterministic fixtures, not diagnosed historically',realSDKChildren=0,HTTPRequests=0,signals=0,sourceHashes={p.name:sha(p.read_bytes()) for p in B.iterdir() if p.is_file()},resources=resources)
data=json.dumps(output,sort_keys=True,separators=(',',':')).encode()+b'\n';inventory.guard(len(data));fd=os.open(P/'TEST-RESULTS.json',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
try:
 at=0
 while at<len(data):n=os.write(fd,data[at:]);assert n>0;at+=n
 os.fsync(fd);assert os.pread(fd,len(data)+1,0)==data
finally:os.close(fd)
fd=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
print(json.dumps(dict(passed=len(results),resources=inventory.guard())))
