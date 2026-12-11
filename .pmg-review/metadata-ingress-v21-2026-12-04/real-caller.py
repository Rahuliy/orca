"""One exact original SDK caller; durable bounded observation precedes validation."""
import hashlib,json,os,stat,selectors,subprocess,time,types,sys
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v21-2026-12-04');B=W/'.pmg-review/metadata-ingress-v21-2026-12-04';ORIGINAL='d35770f5-d22f-47b5-a293-e040c19cd303';SELECTION='msg_e31c1b764382';ENTRY_SHA='ee571f40d646317a40f109540dd175ca6dbe692a2382a3511fb1a6cd446abb3e';CONFIG_SHA='1bc5cd24ce0d9d9cdceb6d149a407bac38dd23824429f5ed387e9ffaff8bd875';SDK='/Library/Developer/CommandLineTools/usr/bin/python3';ARGV=[SDK,'-I','-B',str(B/'ingress.py')];ENV={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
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
  process=launch(ARGV,cwd=str(B),env=ENV,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE);result['originalPopenPID']=process.pid;result['launcherPID']=os.getpid();result['UID']=os.getuid();save()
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

def validate(result,streams,gateSHA):
 if result['state']!='captured-original-exit':return dict(state='unknown',reason='original capture incomplete')
 try:
  child=json.loads(bytes(streams['stdout']).decode())
  if result['exit']!=0 or child.get('state')!='publisher-metadata-candidate-only':return dict(state='HOLD',originalChild=child,reason='original child did not confirm metadata success')
  slot=json.loads(read(P/'ingress.status.bin',8192).split(b'\n',1)[0]);payload=slot['payload'].encode()
  if sha(payload)!=slot['sha256']:raise ValueError('ingress status digest')
  terminal=json.loads(payload);expected=dict(child,originalInvocation=ORIGINAL,step='Z10-terminal',relaunchAllowed=False)
  if terminal!=expected or terminal['facts']['A20-authority']['authoritySHA256']!=gateSHA or terminal['facts']['C10-config-schema']['configSHA256']!=CONFIG_SHA:raise ValueError('original ingress terminal identity')
  observation=child['observation'];response=read(P/'metadata-actual/response.json',262144);http=json.loads(read(P/'metadata-actual/http-terminal.json',8192));intent=json.loads(read(P/'metadata-actual/intent.json',4096))
  if intent.get('invocationId')!=ORIGINAL or intent.get('configSHA256')!=CONFIG_SHA or intent.get('fixtureOnly') is not False or http!=observation or observation['requests']!=1 or observation['measured']['status']!=200 or observation['measured']['observedBytes']!=len(response) or observation['measured']['observedSHA256']!=sha(response):raise ValueError('original HTTP response/readback')
  return dict(state='verified-original-metadata-result',responseBytes=len(response),responseSHA256=sha(response),candidate=observation['candidate'])
 except BaseException as e:return dict(state='unknown',error=fields(e,'original-result-readback'))

def preflight():
 command=read(P/'CALLER-COMMAND.json',8192);c=json.loads(command);review=json.loads(read(P/'caller-independent-review.json',8192));gateBytes=read(P/'execution-selection.json',8192);gate=json.loads(gateBytes)
 if review.get('approved') is not True or review.get('reviewer') in (None,'','orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24') or review.get('callerSHA256')!=sha(read(B/'real-caller.py',32768)) or review.get('commandSHA256')!=sha(command) or review.get('selection')!=SELECTION or review.get('originalInvocation')!=ORIGINAL:raise ValueError('independent exact caller review required')
 if c['childArgv']!=ARGV or c['cwd']!=str(B) or c['childEnvironment']!=ENV or c['originalInvocation']!=ORIGINAL or c['selection']!=SELECTION:raise ValueError('literal caller command')
 if gate.get('approved') is not True or gate.get('executionSelected') is not True or gate.get('selection')!=SELECTION or gate.get('originalInvocation')!=ORIGINAL or gate.get('entrySHA256')!=ENTRY_SHA or gate.get('configSHA256')!=CONFIG_SHA or gate.get('reviewer') in (None,'','orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24'):raise ValueError('exact original root selection')
 entry=read(B/'ingress.py',65536);configBytes=read(P/'CONFIG.json',16384)
 if sha(entry)!=ENTRY_SHA or sha(configBytes)!=CONFIG_SHA:raise ValueError('entry/config identity')
 config=json.loads(configBytes)
 frozen=[(P/'MANIFEST.json','68eb8b9318105918ec484f3a2db99c3c2977be1a83e3a5c9cb4b42aab0b393a5'),(P.parent/'pmg-native-fixed-action-v17-2026-12-04/history-before.json','a844eade8ccf2935f75b41b13047ba8e293a89038453c8ff4d938f43136fd440'),(P.parent/'pmg-native-fixed-action-v17-2026-12-04/history-directory-links.json','39d2ae32b77f495ae7255b604969aa2d5ac22db3a7f67f0fcdde9fd27407385f')]
 for path,want in frozen:
  data=read(path,1048576)
  if sha(data)!=want:raise ValueError('frozen manifest/map identity')
  doc=json.loads(data);rows=doc if isinstance(doc,list) else doc['files']
  for row in rows:
   target=Path(row['path']) if isinstance(doc,list) else Path(doc['roots'][row['root']])/row['path']
   if row['kind']=='symlink':
    if not stat.S_ISLNK(target.lstat().st_mode):raise ValueError('frozen link identity')
    value=os.readlink(target).encode()
   else:value=read(target,8388608)
   if len(value)!=row['bytes'] or sha(value)!=row['sha256']:raise ValueError('frozen history content changed')
 for path,pin in dict(config['sources'],**config['history']).items():
  if sha(read(Path(path),1048576))!=pin:raise ValueError('source/history evidence changed')
 for pin in config['physical']:
  path=Path(pin['path']).resolve(strict=True);s=path.stat()
  if str(path)!=pin['realPath'] or (s.st_dev,s.st_ino,s.st_size)!=(pin['device'],pin['inode'],pin['bytes']) or sha(read(path,1048576))!=pin['sha256']:raise ValueError('physical runtime/CA changed')
 key='__CF_USER_TEXT_ENCODING';v=os.environ.get(key,'');import re
 match=re.fullmatch(config['childContract']['numericPattern'],v)
 if set(os.environ)!=set(config['childContract']['childKeys']) or any(os.environ.get(k)!=value for k,value in ENV.items()) or sha(v.encode())!=config['childContract']['addedValueSHA256'] or sha(encode(sorted(os.environ)))!=config['childContract']['childKeySetSHA256'] or not match or int(match.group(1),16)!=os.getuid() or os.getuid()!=501:raise ValueError('caller SDK child environment')
 module=types.ModuleType('entry');module.__file__=str(B/'ingress.py');exec(compile(entry,module.__file__,'exec'),module.__dict__);module.guard(0,True)
 for p in [P/n for n in ['caller.intent.json','caller.status.bin','caller.capture.bin','ingress.intent.json','ingress.status.bin','metadata-actual','metadata-actual.intent.json']]:
  if os.path.lexists(p):raise ValueError('original case consumed or unknown; no relaunch')
 return config,sha(gateBytes),lambda extra=0:module.guard(extra,False)
def main():
 if sys.argv[1:]:raise ValueError('no caller arguments')
 recorder=None
 try:
  config,gateSHA,guard=preflight();recorder=Recorder(P,dict(originalInvocation=ORIGINAL,selection=SELECTION,argv=ARGV,cwd=str(B),environment=ENV,entrySHA256=ENTRY_SHA,configSHA256=CONFIG_SHA,gateSHA256=gateSHA,callerSHA256=sha(read(B/'real-caller.py',32768))),guard)
  result,streams=observe(recorder,launch=subprocess.Popen,pipes=Pipes,clock=time.monotonic,guard=guard)
  # The completed raw capture above is durable before any JSON/receipt validation.
  validation=validate(result,streams,gateSHA);summary=dict(result,validation=validation)
  try:recorder.record(dict(summary,phase='validation-recorded'))
  except BaseException as e:summary.update(state='unknown',validationPersistenceError=fields(e,'validation-status'))
  payload=encode(summary)
  if len(payload)>8192:payload=encode(dict(state='unknown',originalInvocation=ORIGINAL,relaunchAllowed=False,reason='caller output bound'))
  print(payload.decode());return 0 if summary['state']=='captured-original-exit' and validation['state']=='verified-original-metadata-result' and not recorder.failed else 1
 except BaseException as e:
  print(encode(dict(state='unknown',phase='caller-preflight-or-intent',error=fields(e,'pre-Popen'),relaunchAllowed=False)).decode());return 1
 finally:
  if recorder is not None:recorder.close()
if __name__=='__main__':raise SystemExit(main())
