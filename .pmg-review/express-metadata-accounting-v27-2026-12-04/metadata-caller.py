"""One exact SDK caller per selected package; observed exit precedes validation."""
import hashlib,json,os,stat,selectors,subprocess,time,types,sys
from pathlib import Path
SDK='/Library/Developer/CommandLineTools/usr/bin/python3';PREFIX=None;ORIGINAL=None;ARGV=None;CHILD_CWD=None;ENV={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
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
  fd=os.open(self.root/(PREFIX+'-caller.intent.json'),os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
  try:
   payload=encode(dict(intent,state='unknown',relaunchAllowed=False))
   if len(payload)>4096:raise ValueError('caller intent bound')
   write_all(fd,payload);os.fsync(fd);identity=os.fstat(fd);current=(self.root/(PREFIX+'-caller.intent.json')).lstat()
   if not stat.S_ISREG(current.st_mode) or identity.st_nlink!=1 or identity.st_uid!=os.getuid() or (identity.st_dev,identity.st_ino)!=(current.st_dev,current.st_ino) or os.pread(fd,len(payload)+1,0)!=payload:raise OSError('caller intent identity/readback')
  finally:os.close(fd)
  self.sync()
  try:
   for name,size in [((PREFIX+'-caller.status.bin'),8192),((PREFIX+'-caller.capture.bin'),16384)]:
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
   block=envelope+b'\n'+b'\0'*(8191-len(envelope));fd=self.fds[(PREFIX+'-caller.status.bin')];write_all(fd,block);os.fsync(fd);self.verify((PREFIX+'-caller.status.bin'),8192)
   if os.pread(fd,8192,0)!=block:raise ValueError('caller slot readback')
  except BaseException:self.failed=True;raise
 def capture(self,name,value):
  try:
   if name not in ('stdout','stderr') or self.offset+len(value)>16384 or len(self.frames)>=128:raise ValueError('caller capture/frame cap')
   if not value:return
   fd=self.fds[(PREFIX+'-caller.capture.bin')];write_all(fd,value,self.offset);os.fsync(fd);self.verify((PREFIX+'-caller.capture.bin'),16384)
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

W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v27-2026-12-04';B=W/'.pmg-review/express-metadata-accounting-v27-2026-12-04'
COORDINATION_SHA256='6f7d8e58760e7949ed3efbbec0848110de5df76f8d4a5c5fb0cbdcfb93a71c12'
def paths(root):return [Path(d)/n for d,ds,fs in os.walk(root,followlinks=False) for n in fs+[n for n in ds if (Path(d)/n).is_symlink()]]
def _checked(path,cap):
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  s=os.fstat(fd)
  if not stat.S_ISREG(s.st_mode) or s.st_size>cap:raise ValueError('COORDINATION_KIND_CAP')
  data=b''
  while len(data)<=cap:
   part=os.read(fd,min(65536,cap+1-len(data)))
   if not part:break
   data+=part
  key=lambda q:(q.st_dev,q.st_ino,q.st_size,q.st_mtime_ns)
  if len(data)!=s.st_size or key(s)!=key(os.fstat(fd)) or key(s)!=key(Path(path).lstat()):raise ValueError('COORDINATION_CHANGED')
  return data,s
 finally:os.close(fd)
def _coordination():
 raw,_=_checked(B/'COORDINATION-PINS.json',16384)
 if hashlib.sha256(raw).hexdigest()!=COORDINATION_SHA256:raise ValueError('COORDINATION_MAP_CHANGED')
 doc=json.loads(raw);rows=doc['files'];expected={Path(q['path']) for q in rows}
 if len(rows)!=30 or len(expected)!=30 or expected!=set(R.glob('pmg*spec*.md')):raise ValueError('COORDINATION_SET_CHANGED')
 for q in rows:
  data,s=_checked(Path(q['path']),8388608)
  if (s.st_dev,s.st_ino,len(data),hashlib.sha256(data).hexdigest())!=(q['device'],q['inode'],q['bytes'],q['sha256']):raise ValueError('COORDINATION_IDENTITY_CHANGED')
 return expected
def _ledger(allpaths,ownpaths,newpaths,sizes,free,extra=0,effect=None):
 if effect not in (None,'core','static') or type(extra) is not int or extra<0:raise ValueError('RESOURCE_ARGUMENT')
 allpaths=set(allpaths);ownpaths=set(ownpaths);newpaths=set(newpaths)
 if not newpaths<=ownpaths<=allpaths:raise ValueError('RESOURCE_ROOT_MEMBERSHIP')
 used=sum(sizes[p] for p in allpaths);own=sum(sizes[p] for p in ownpaths);new=sum(sizes[p] for p in newpaths);actual={}
 for key in ['core','static']:
  names={key+'-'+n for n in ['caller.intent.json','caller.status.bin','caller.capture.bin','ingress.intent.json','ingress.status.bin','independent-review.json','execution-selection.json']};names.add('metadata-'+key+'.intent.json')
  actual[key]=sum(sizes[p] for p in newpaths if p.parent==P and p.name in names or P/('metadata-'+key) in p.parents)
 source=own-sum(actual.values());newsource=new-sum(actual.values());remaining_source=786432-source-(extra if effect is None else 0);remaining_new=155648-newsource-(extra if effect is None else 0);remaining={key:524288-actual[key]-(extra if effect==key else 0) for key in actual};projected=used+extra+remaining_source+sum(remaining.values())+321438+478623+267488+524288+8388608+8192
 if free<5375135956 or remaining_source<0 or remaining_new<0 or min(remaining.values())<0 or max(sizes.values(),default=0)>8388608 or projected>67108864:raise ValueError('RESOURCE_HOLD')
 return dict(free=free,cumulative=used,combinedOwn=own,combinedSource=source,sourceCap=786432,remainingSource=remaining_source,successorOwn=new,successorSource=newsource,successorCap=155648,remainingSuccessor=remaining_new,actualEffects=actual,remainingEffects=remaining,previousV25Carry=321438,oldArchive=478623,oldMetadata=267488,Worker=524288,native=8388608,relay=8192,projectedWithWholePreparationAndBothEffects=projected,globalCap=67108864,countedPaths=len(allpaths))
def guard(extra=0,effect=None):
 roots=[R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,28)]+[W/'.pmg-review',R/'pmg-sdk-environment-original-probe-2026-12-04']
 coordinate=_coordination();standalone=set(R.glob('pmg-v*-*review-2026-12-04.*'));allpaths=set(p for root in roots for p in paths(root))|standalone|coordinate
 oldP=R/'pmg-native-fixed-action-v26-2026-12-04';oldB=W/'.pmg-review/express-metadata-pair-v26-2026-12-04';newpaths=set(paths(P)+paths(B));ownpaths=set(paths(oldP)+paths(oldB))|newpaths;sizes={p:p.lstat().st_size for p in allpaths|ownpaths}
 devices={p.stat().st_dev for p in [W,P,B]}
 if len(devices)!=1:raise ValueError('RESOURCE_VOLUME_CHANGED')
 free=min(os.statvfs(p).f_bavail*os.statvfs(p).f_frsize for p in [W,P])
 result=_ledger(allpaths,ownpaths,newpaths,sizes,free,extra,effect);result.update(coordinationFiles=len(coordinate),coordinationBytes=sum(sizes[p] for p in coordinate),sameVolumeDevice=next(iter(devices)))
 return result
def local_root():
 global PREFIX,ORIGINAL
 packages={'core':'9235dc37-0f6c-5b4d-8edd-4af9bd5a6702','static':'edd13b25-c7b4-5cc0-b65e-223d75be7cab'}
 if len(sys.argv)<2 or sys.argv[1] not in packages:raise ValueError('PACKAGE_UNSELECTED')
 PREFIX=sys.argv[1];ORIGINAL=packages[PREFIX];path=Path(__file__).absolute()
 if path==B/'metadata-caller.py':return P,False,path.parent
 import re
 if path.name=='metadata-caller.py' and path.parent.name=='source' and path.parent.parent.parent==P/'synthetic-cli' and re.fullmatch('[a-z0-9_-]{1,32}',path.parent.parent.name):return path.parent.parent,True,path.parent
 raise ValueError('CALLER_LOCATION')
def load_entry(path):
 data=read(path,65536);module=types.ModuleType('metadata_entry');module.__file__=str(path);exec(compile(data,str(path),'exec'),module.__dict__);return module

def validate(result,streams,root,binding,config_hash,selected):
 if result['state']!='captured-original-exit':return dict(state='unknown',reason='original-capture-unconfirmed')
 try:
  child=json.loads(bytes(streams['stdout']).decode());env=json.loads(read(root/(PREFIX+'-ingress.status.bin'),8192).split(b'\n',1)[0]);payload=env['payload'].encode()
  if sha(payload)!=env['sha256'] or json.loads(payload)!=dict(child,step='Z10-terminal') or child.get('originalInvocation')!=ORIGINAL or child.get('packageKey')!=PREFIX:raise ValueError('ORIGINAL_INGRESS_TERMINAL')
  if result['exit']!=0 or child.get('state')!='publisher-metadata-candidate-only':return dict(state='HOLD',originalState=child.get('state'),originalStep=child.get('rejectingStep'),originalCode=child.get('code') or child.get('observation',{}).get('code'))
  directory=root/('metadata-'+PREFIX);body=read(directory/'response.json',262144);http=json.loads(read(directory/'http-terminal.json',8192));claim=json.loads(read(root/('metadata-'+PREFIX+'.intent.json'),4096));status=json.loads(read(directory/'status.bin',8192).split(b'\n',1)[0]);slot=status['payload'].encode()
  if sha(slot)!=status['sha256']:raise ValueError('STORE_STATUS_DIGEST')
  record=json.loads(slot);intent=dict(originalInvocation=ORIGINAL,packageKey=PREFIX,binding=binding,fixtureOnly=selected['mode']=='synthetic')
  if claim['intent']!=intent or record!=dict(http,intent=intent) or http!=child['observation'] or child['binding']!=binding or child['configSHA256']!=config_hash or http['originalInvocation']!=ORIGINAL or http['requests']!=1 or http['url']!=selected['package']['url'] or http['package']!=selected['package']['name'] or http['measured']['status']!=200 or http['measured']['observedBytes']!=len(body) or http['measured']['observedSHA256']!=sha(body):raise ValueError('ORIGINAL_HTTP_RESPONSE')
  return dict(state='verified-original-metadata-result',responseBytes=len(body),responseSHA256=sha(body),candidate=http['candidate'],compatibilityQualified=False,archiveRequested=False)
 except BaseException as error:return dict(state='unknown',error=fields(error,'original-result-readback'))

def main():
 global ARGV,CHILD_CWD
 recorder=None;result=dict(state='unknown',relaunchAllowed=False);phase='J00-caller-intent'
 try:
  root,fixture,source=local_root();ARGV=[SDK,'-I','-B',str(source/'metadata-ingress.py'),PREFIX]
  recorder=Recorder(root,dict(originalInvocation=ORIGINAL,packageKey=PREFIX,argv=ARGV,cwd=str(source),environment=ENV,callerSHA256=sha(read(Path(__file__),65536)),launcherPID=os.getpid(),UID=os.getuid()),lambda extra=0:guard(extra,None if fixture else PREFIX))
  phase='V10-before-helper-contract';recorder.record(dict(state='checking',phase=phase))
  if sys.argv[1:]!=[PREFIX]:raise ValueError('CALLER_ARGV')
  gate=json.loads(read(root/(PREFIX+'-execution-selection.json'),8192));review_bytes=read(root/(PREFIX+'-independent-review.json'),8192);review=json.loads(review_bytes);entry_bytes=read(source/'metadata-ingress.py',65536);raw=read(root/('CONFIG-'+PREFIX+'.json'),32768);command=read(root/('RUN-COMMAND-'+PREFIX+'.json'),8192)
  for authority in [gate,review]:
   if authority.get('approved') is not True or authority.get('reviewer') in (None,'','orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24') or authority.get('originalInvocation')!=ORIGINAL or authority.get('packageKey')!=PREFIX or authority.get('entrySHA256')!=sha(entry_bytes) or authority.get('callerSHA256')!=sha(read(Path(__file__),65536)) or authority.get('configSHA256')!=sha(raw) or authority.get('commandSHA256')!=sha(command):raise ValueError('PRELOAD_AUTHORITY_BINDING')
  if gate.get('executionSelected') is not True or gate.get('reviewSHA256')!=sha(review_bytes) or gate.get('selection') in (None,'','msg_fc15b90dc7e8') or (fixture and (gate.get('selection')!='synthetic-only' or gate.get('reviewer')!='synthetic-only' or review.get('reviewer')!='synthetic-only')):raise ValueError('PRELOAD_EXECUTION_AUTHORITY')
  entry=load_entry(source/'metadata-ingress.py');selected,cmd,snapshots,binding=entry.verify_contract(root,fixture,source/'metadata-ingress.py',PREFIX)
  for name in [PREFIX+'-ingress.intent.json',PREFIX+'-ingress.status.bin','metadata-'+PREFIX,'metadata-'+PREFIX+'.intent.json']:
   if os.path.lexists(root/name):raise ValueError('CONSUMED_OR_UNKNOWN')
  CHILD_CWD=source;result,streams=observe(recorder,launch=subprocess.Popen,pipes=Pipes,clock=time.monotonic,guard=lambda:guard(0,None if fixture else PREFIX));result['validation']=validate(result,streams,root,binding,sha(raw),selected);result['phase']='validation-recorded';recorder.record(result)
 except BaseException as error:
  result.update(state='unknown',phase=phase,error=fields(error,phase))
  if recorder:
   try:recorder.record(result)
   except BaseException:result['observationPersistence']='unknown'
 finally:
  if recorder:recorder.close()
 data=encode(result)
 if len(data)>16384:result=dict(state='unknown',code='CALLER_OUTPUT_CAP',originalInvocation=ORIGINAL,relaunchAllowed=False);data=encode(result)
 print(data.decode());return 0 if result.get('validation',{}).get('state')=='verified-original-metadata-result' and result.get('state')=='captured-original-exit' else 1
if __name__=='__main__':raise SystemExit(main())
