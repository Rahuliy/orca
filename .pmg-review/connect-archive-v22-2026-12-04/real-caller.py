"""Inactive exact SDK original caller; observations precede receipt validation."""
import hashlib,json,os,stat,selectors,subprocess,time,types,sys
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v22-2026-12-04');B=W/'.pmg-review/connect-archive-v22-2026-12-04'
SDK='/Library/Developer/CommandLineTools/usr/bin/python3';ORIGINAL='3c7cf165-a1a1-421c-b419-977748ebcfc7';ENV={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'};ARGV=[SDK,'-I','-B',str(B/'archive-ingress.py')]
def sha(v):return hashlib.sha256(v).hexdigest()
def encode(v):return json.dumps(v,sort_keys=True,separators=(',',':')).encode()
def read(path,cap):
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  before=os.fstat(fd)
  if not stat.S_ISREG(before.st_mode) or before.st_size>cap:raise ValueError('selected read bound')
  value=b''
  while True:
   b=os.read(fd,min(65536,cap+1-len(value)))
   if not b:break
   value+=b
   if len(value)>cap:raise ValueError('selected read cap')
  current=Path(path).lstat();key=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
  if not stat.S_ISREG(current.st_mode) or key(before)!=key(os.fstat(fd)) or key(before)!=key(current) or len(value)!=before.st_size:raise ValueError('input identity changed')
  return value
 finally:os.close(fd)
def fields(e,phase):return dict(phase=phase,type=type(e).__name__[:64],errno=getattr(e,'errno',None),code=getattr(e,'code',None))
def write_all(fd,value,offset=0):
 done=0
 while done<len(value):
  n=os.pwrite(fd,value[done:],offset+done)
  if n<=0:raise OSError('zero caller write')
  done+=n
class Recorder:
 def __init__(self,root,intent,guard):
  self.root=Path(root);self.fds={};self.ids={};self.failed=False;self.offset=0;self.frames=[];self.guard=guard;self.directory=self.root.lstat();guard(28672)
  for p in (self.root,self.root.parent):
   fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY)
   try:
    info=os.fstat(fd)
    if p==self.root and (info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)!=0o700):raise ValueError('private owned anchor')
    os.fsync(fd)
   finally:os.close(fd)
  fd=os.open(self.root/'caller.intent.json',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
  try:
   payload=encode(dict(intent,state='unknown',relaunchAllowed=False))
   if len(payload)>4096:raise ValueError('caller intent bound')
   write_all(fd,payload);os.fsync(fd);identity=os.fstat(fd);current=(self.root/'caller.intent.json').lstat()
   if not stat.S_ISREG(current.st_mode) or identity.st_nlink!=1 or identity.st_uid!=os.getuid() or (identity.st_dev,identity.st_ino)!=(current.st_dev,current.st_ino) or os.pread(fd,len(payload)+1,0)!=payload:raise OSError('caller intent identity/readback')
  finally:os.close(fd)
  self.sync()
  try:
   for name,size in [('caller.status.bin',8192),('caller.capture.bin',16384)]:
    fd=os.open(self.root/name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);self.fds[name]=fd;self.ids[name]=os.fstat(fd);write_all(fd,b'\0'*size);os.fsync(fd)
   self.sync();self.record(dict(phase='before-original-Popen',state='unknown',originalInvocation=ORIGINAL))
  except BaseException:self.close();raise
 def sync(self):
  fd=os.open(self.root,os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY)
  try:os.fsync(fd)
  finally:os.close(fd)
 def verify(self,name,size):
  d=self.root.lstat();n=(self.root/name).lstat();initial=self.ids[name]
  if not stat.S_ISDIR(d.st_mode) or (d.st_dev,d.st_ino)!=(self.directory.st_dev,self.directory.st_ino) or not stat.S_ISREG(n.st_mode) or (n.st_dev,n.st_ino,n.st_size)!=(initial.st_dev,initial.st_ino,size):raise ValueError('caller output identity')
 def record(self,value):
  try:
   payload=encode(dict(value,originalInvocation=ORIGINAL,relaunchAllowed=False,frames=self.frames));envelope=encode(dict(payload=payload.decode(),sha256=sha(payload)))
   if len(envelope)>8191:raise ValueError('caller slot cap')
   block=envelope+b'\n'+b'\0'*(8191-len(envelope));fd=self.fds['caller.status.bin'];write_all(fd,block);os.fsync(fd);self.verify('caller.status.bin',8192)
   if os.pread(fd,8192,0)!=block:raise ValueError('caller slot readback')
  except BaseException:self.failed=True;raise
 def capture(self,name,value):
  try:
   if name not in ('stdout','stderr') or self.offset+len(value)>16384 or len(self.frames)>=128:raise ValueError('caller capture/frame cap')
   if not value:return
   fd=self.fds['caller.capture.bin'];write_all(fd,value,self.offset);os.fsync(fd);self.verify('caller.capture.bin',16384)
   if os.pread(fd,len(value),self.offset)!=value:raise ValueError('caller stream readback')
   self.frames.append([name,self.offset,len(value)]);self.offset+=len(value)
  except BaseException:self.failed=True;raise
 def close(self):
  for fd in self.fds.values():
   try:os.close(fd)
   except OSError:pass
  self.fds={}
class Pipes:
 def __init__(self,process):
  self.selector=selectors.DefaultSelector()
  try:
   for name,pipe in [('stdout',process.stdout),('stderr',process.stderr)]:os.set_blocking(pipe.fileno(),False);self.selector.register(pipe,selectors.EVENT_READ,name)
  except BaseException:self.close();raise
 def read(self,timeout):
  result=[]
  for key,_ in self.selector.select(timeout):
   value=os.read(key.fd,4096)
   if not value:self.selector.unregister(key.fileobj);key.fileobj.close()
   result.append((key.data,value))
  return result
 def closed(self):return not bool(self.selector.get_map())
 def close(self):
  for key in list(self.selector.get_map().values()):key.fileobj.close()
  self.selector.close()
def observe(recorder,*,launch,pipes,clock,guard):
 process=None;channel=None;started=clock();streams={'stdout':bytearray(),'stderr':bytearray()};result=dict(state='unknown',phase='pre-Popen',exit=None,exitAuthoritative=False,originalHandleReaped=False,captureComplete=False,seenBytes=0,errors=[],signalsSent=0,relaunchAllowed=False)
 def save():recorder.record(result)
 try:
  guard();save();result['phase']='original-Popen'
  process=launch(ARGV,cwd=str(CHILD_CWD),env=ENV,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE);result['originalPopenPID']=process.pid;result['launcherPID']=os.getpid();result['UID']=os.getuid();save()
  channel=pipes(process);result['phase']='capture'
  while clock()-started<20:
   guard()
   for name,value in channel.read(.05):
    if not value:continue
    result['seenBytes']+=len(value)
    if result['seenBytes']>16384:raise ValueError('combined stream cutoff')
    recorder.capture(name,value);streams[name].extend(value);save()
   result['exit']=process.poll()
   if result['exit'] is not None and channel.closed():result['captureComplete']=True;break
  if not result['captureComplete']:raise TimeoutError('original caller capture deadline/streams unknown')
 except BaseException as e:result['errors'].append(fields(e,result['phase']))
 finally:
  if process is not None:
   try:
    status=process.poll()
    if status is not None:result.update(exit=process.wait(timeout=0),exitAuthoritative=True,originalHandleReaped=True)
   except BaseException as e:result['errors'].append(fields(e,'original-handle-wait'))
  if channel is not None:
   try:channel.close()
   except BaseException as e:result['errors'].append(fields(e,'pipes-close'))
  elif process is not None:
   for name in ('stdout','stderr'):
    value=getattr(process,name,None)
    if value is not None:
     try:value.close()
     except BaseException as e:result['errors'].append(fields(e,'unregistered-pipe-close'))
  result.update(elapsedSeconds=round(clock()-started,6),stdoutBytes=len(streams['stdout']),stderrBytes=len(streams['stderr']),stdoutSHA256=sha(streams['stdout']),stderrSHA256=sha(streams['stderr']),phase='observed-before-validation')
  if result['exitAuthoritative'] and result['originalHandleReaped'] and result['captureComplete'] and not result['errors'] and not recorder.failed:result['state']='captured-original-exit'
  try:save()
  except BaseException as e:result.update(state='unknown',observationPersistenceError=fields(e,'observation-status'))
 return result,streams

W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v22-2026-12-04';B=W/'.pmg-review/connect-archive-v22-2026-12-04'
def paths(root):
 return [Path(d)/n for d,ds,fs in os.walk(root,followlinks=False) for n in fs+[n for n in ds if (Path(d)/n).is_symlink()]]
def guard(extra=0,effect=False):
 roots=[R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,23)]+[W/'.pmg-review',R/'pmg-sdk-environment-original-probe-2026-12-04']
 allpaths=[p for root in roots for p in paths(root)]+[p for p in R.glob('pmg-v*-*review-2026-12-04.*') if p.is_file() and not p.is_symlink()]
 ownpaths=paths(P)+paths(B);effectnames={'caller.intent.json','caller.status.bin','caller.capture.bin','ingress.intent.json','ingress.status.bin','acquisition-intent.json','acquisition-terminal.json','execution-selection.json','independent-review.json'}
 cache={};transient=0
 def size(p):
  nonlocal transient
  if p in cache:return cache[p]
  try:n=p.lstat().st_size
  except FileNotFoundError:
   parent=p.parent
   if p.name!='.verified-input.partial' or parent.name!='actual-inspection' or P not in parent.parents or parent.lstat().st_uid!=501 or stat.S_IMODE(parent.lstat().st_mode)!=0o700:raise
   n=32768;transient+=n
  cache[p]=n;return n
 actual=sum(size(p) for p in ownpaths if p.parent==P and p.name in effectnames or P/'actual-inspection' in p.parents)
 used=sum(size(p) for p in allpaths);own=sum(size(p) for p in ownpaths);free=min(os.statvfs(p).f_bavail*os.statvfs(p).f_frsize for p in [W,P]);remaining=524288-actual-(extra if effect else 0)
 source=own-actual+(0 if effect else extra);projected=used+extra+remaining+267488+524288+8388608+8192
 if free<5375135956 or max((size(p) for p in allpaths),default=0)>8388608 or source>1048576 or remaining<0 or own+extra+remaining>1572864 or projected>67108864:raise ValueError('RESOURCE_HOLD')
 return dict(transientMissingCharged=transient,free=free,cumulative=used,paths=len(allpaths),own=own,source=source,futureArchive=524288,actualArchiveDrawn=actual,remainingArchive=remaining,oldMetadataHeld=267488,outstandingWorker=524288,nativeHeadroom=8388608,relay=8192,projected=projected,aggregateCap=67108864)
def local_root():
 path=Path(__file__).absolute()
 if path==B/'real-caller.py':return P,False,path.parent
 import re
 if path.name=='real-caller.py' and path.parent.name=='source' and path.parent.parent.parent==P/'synthetic-cli' and re.fullmatch('[a-z0-9_-]{1,32}',path.parent.parent.name):return path.parent.parent,True,path.parent
 raise ValueError('CALLER_LOCATION')
def load_entry(path):
 data=read(path,65536);module=types.ModuleType('archive_entry');module.__file__=str(path);exec(compile(data,str(path),'exec'),module.__dict__);return module

def validate(result,streams,entry,root,fixture,config,snapshots,binding):
 if result['state']!='captured-original-exit':return dict(state='unknown',reason='original-capture-unconfirmed')
 try:
  child=json.loads(bytes(streams['stdout']).decode());slot=json.loads(read(root/'ingress.status.bin',8192).split(b'\n',1)[0]);payload=slot['payload'].encode()
  if sha(payload)!=slot['sha256']:raise ValueError('INGRESS_STATUS_DIGEST')
  terminal=json.loads(payload)
  if terminal!=dict(child,step='Z10-terminal') or terminal.get('originalInvocation')!=ORIGINAL:raise ValueError('ORIGINAL_TERMINAL')
  if result['exit']!=0 or child.get('state')!='accepted-diagnostic':return dict(state='HOLD',originalState=child.get('state'),originalStep=child.get('step'),originalCode=child.get('code'))
  observation=child['observation'];acquisition=json.loads(read(root/'acquisition-terminal.json',8192));intent=json.loads(read(root/'acquisition-intent.json',8192))
  if observation!=acquisition or child['binding']!=binding or child['configSHA256']!=sha(read(root/'CONFIG.json',32768)) or acquisition['original_invocation']!=ORIGINAL or intent['original_invocation']!=ORIGINAL or intent['binding']!=binding:raise ValueError('ORIGINAL_ACQUISITION')
  bundle=entry.Bundle(root,fixture,snapshots,binding);parser=bundle.load('parser.py');recorded=parser.recover(parser.Store.existing(root/'actual-inspection'))
  if not parser.inspection_success(acquisition['inspection']) or recorded!=acquisition['inspection']['durable_recovery']:raise ValueError('ORIGINAL_PARSER_RECOVERY')
  return dict(state='verified-original-diagnostic',recorded=recorded,compressedBytes=acquisition['compressed_bytes'],compressedSHA256=acquisition['compressed_sha256'],compatibilityQualified=False,operationalAdmission=False)
 except BaseException as error:return dict(state='unknown',error=fields(error,'original-result-readback'))

def main():
 global ARGV,CHILD_CWD
 recorder=None;result=dict(state='unknown',relaunchAllowed=False,originalInvocation=ORIGINAL);phase='J00-caller-intent'
 try:
  root,fixture,source=local_root();ARGV=[SDK,'-I','-B',str(source/'archive-ingress.py')]
  recorder=Recorder(root,dict(originalInvocation=ORIGINAL,argv=ARGV,cwd=str(source),environment=ENV,callerSHA256=sha(read(Path(__file__),65536)),launcherPID=os.getpid(),UID=os.getuid()),lambda extra=0:guard(extra,not fixture))
  phase='V10-before-helper-contract';recorder.record(dict(state='checking',phase=phase))
  if sys.argv[1:]:raise ValueError('CALLER_ARGV')
  gate=json.loads(read(root/'execution-selection.json',8192));review_bytes=read(root/'independent-review.json',8192);review=json.loads(review_bytes);entry_bytes=read(source/'archive-ingress.py',65536)
  for authority in (gate,review):
   if authority.get('approved') is not True or authority.get('reviewer') in (None,'','orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24') or authority.get('entrySHA256')!=sha(entry_bytes) or authority.get('callerSHA256')!=sha(read(Path(__file__),65536)) or authority.get('originalInvocation')!=ORIGINAL or authority.get('configSHA256')!=sha(read(root/'CONFIG.json',32768)) or authority.get('commandSHA256')!=sha(read(root/'RUN-COMMAND.json',8192)):raise ValueError('PRELOAD_AUTHORITY_BINDING')
  if gate.get('executionSelected') is not True or gate.get('reviewSHA256')!=sha(review_bytes) or gate.get('selection') in (None,'','msg_987ff3614b4b') or (fixture and (gate.get('selection')!='synthetic-only' or gate.get('reviewer')!='synthetic-only' or review.get('reviewer')!='synthetic-only')):raise ValueError('PRELOAD_EXECUTION_AUTHORITY')
  entry=load_entry(source/'archive-ingress.py');config,command,snapshots,binding=entry.verify_contract(root,fixture,source/'archive-ingress.py')
  for name in ['ingress.intent.json','ingress.status.bin','acquisition-intent.json','acquisition-terminal.json','actual-inspection']:
   if os.path.lexists(root/name):raise ValueError('CONSUMED_OR_UNKNOWN')
  # Only the literal cwd changes for the private fake CLI; budget roots remain fixed.
  CHILD_CWD=source;result,streams=observe(recorder,launch=subprocess.Popen,pipes=Pipes,clock=time.monotonic,guard=lambda:guard(0,not fixture))
  result['validation']=validate(result,streams,entry,root,fixture,config,snapshots,binding);result['phase']='validation-recorded';recorder.record(result)
 except BaseException as error:
  result.update(state='unknown',phase=phase,error=fields(error,phase))
  if recorder:
   try:recorder.record(result)
   except BaseException:result['observationPersistence']='unknown'
 finally:
  if recorder:recorder.close()
 data=encode(result)
 if len(data)>16384:result=dict(state='unknown',code='CALLER_OUTPUT_CAP',originalInvocation=ORIGINAL,relaunchAllowed=False);data=encode(result)
 print(data.decode())
 return 0 if result.get('validation',{}).get('state')=='verified-original-diagnostic' and result.get('state')=='captured-original-exit' else 1
if __name__=='__main__':raise SystemExit(main())
