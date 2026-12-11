"""Inactive fixed Seatbelt SDK case; requires a separate exact-source selection."""
import ast,hashlib,json,os,re,stat,subprocess,sys,time,types
from pathlib import Path
B=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action/.pmg-review/sdk-boundary-v30-2026-12-04');CONFIG_SHA256='93169e1ec8a984da437a57aea0308095eae24c5d3347a4572575c1ee5441f699';SOURCE_SELECTION='msg_ebaa358bed75';ENV={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
def sha(data):return hashlib.sha256(data).hexdigest()
def encode(value):return json.dumps(value,sort_keys=True,separators=(',',':')).encode()
def authority_matches(authority,binding):
 return all(authority.get(key)==value for key,value in binding.items()) and authority.get('reviewer')=='orca_session_id:777fcd7b-688f-46cc-b327-925a60251175' and authority.get('scope')=='source-free-sdk-seatbelt-inert-only'
def read(path,cap=8388608):
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  s=os.fstat(fd)
  if not stat.S_ISREG(s.st_mode) or s.st_size>cap:raise ValueError('INPUT_BOUND')
  parts=[];count=0
  while True:
   data=os.read(fd,min(65536,cap+1-count))
   if not data:break
   count+=len(data)
   if count>cap:raise ValueError('INPUT_BOUND')
   parts.append(data)
  key=lambda q:(q.st_dev,q.st_ino,q.st_size,q.st_mtime_ns)
  if count!=s.st_size or key(s)!=key(os.fstat(fd)) or key(s)!=key(Path(path).lstat()):raise ValueError('INPUT_CHANGED')
  return b''.join(parts)
 finally:os.close(fd)
def snapshot(pin):
 path=Path(pin['path']).resolve(strict=True)
 if str(path)!=pin['realPath']:raise ValueError('PHYSICAL_PATH')
 s=path.lstat()
 if (s.st_dev,s.st_ino,s.st_size)!=(pin['device'],pin['inode'],pin['bytes']):raise ValueError('PHYSICAL_IDENTITY')
 data=read(path)
 if sha(data)!=pin['sha256']:raise ValueError('CONTENT_IDENTITY')
 return data
def load(pin):
 module=types.ModuleType('verified_component');module.__file__=pin['path'];exec(compile(snapshot(pin),pin['path'],'exec'),module.__dict__);return module
def projected_class(pin):
 tree=ast.parse(snapshot(pin));node=next(value for value in tree.body if isinstance(value,ast.ClassDef) and value.name=='Pipes');ns={'os':os,'selectors':__import__('selectors')};exec(compile(ast.Module(body=[node],type_ignores=[]),'<exact-v23-Pipes>','exec'),ns);return ns['Pipes']
def write_fixed(path,data,cap):
 if len(data)>cap:raise ValueError('OUTPUT_BOUND')
 fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:
  at=0
  while at<len(data):
   n=os.write(fd,data[at:])
   if n<=0:raise OSError('ZERO_WRITE')
   at+=n
  os.fsync(fd);s=os.fstat(fd);now=path.lstat()
  if s.st_uid!=501 or s.st_nlink!=1 or (s.st_dev,s.st_ino)!=(now.st_dev,now.st_ino) or os.pread(fd,len(data)+1,0)!=data:raise ValueError('OUTPUT_READBACK')
 finally:os.close(fd)
 fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
 try:os.fsync(fd)
 finally:os.close(fd)
def main():
 started=time.monotonic();store=None;result=dict(state='unknown',relaunchAllowed=False,signalsSent=0);phase='A00-config';holder=[]
 try:
  if sys.argv!=[str(B/'fixed-caller.py')]:raise ValueError('CALLER_LITERAL_ARGV')
  raw=read(B/'CONFIG.json',32768)
  if sha(raw)!=CONFIG_SHA256:raise ValueError('CONFIG_BINDING')
  c=json.loads(raw);out=Path(c['outputRoot']);review_raw=read(c['reviewPath'],8192);review=json.loads(review_raw);gate_raw=read(c['selectionPath'],8192);gate=json.loads(gate_raw)
  binding=dict(approved=True,original=c['original'],callerSHA256=sha(read(Path(__file__))),configSHA256=sha(raw),profileSHA256=c['profile']['sha256'],commandSHA256=c['commandSHA256'],sourceMapSHA256=sha(encode(c['helpers'])),runtimeSHA256=c['sdk']['sha256'],sandboxSHA256=c['sandbox']['sha256'])
  for authority in [review,gate]:
   if not authority_matches(authority,binding):raise ValueError('INDEPENDENT_BINDING')
  if gate.get('reviewSHA256')!=sha(review_raw) or gate.get('executionSelected') is not True or not re.fullmatch('msg_[0-9a-f]{12}',gate.get('selection','')) or gate.get('selection') in (SOURCE_SELECTION,'msg_2f8025039a7b'):raise ValueError('SEPARATE_SELECTION')
  phase='R00-inputs'
  if Path(sys.executable).resolve(strict=True)!=Path(c['sdk']['realPath']):raise ValueError('CALLER_INTERPRETER_PATH')
  snapshot(c['sdk']);snapshot(c['sandbox']);snapshot(c['profile']);command_raw=read(B/'COMMAND.json',8192)
  if sha(command_raw)!=c['commandSHA256'] or json.loads(command_raw)!=c['command']:raise ValueError('LITERAL_COMMAND')
  for pin in c['namedInputs']:snapshot(pin)
  for pin in c['helpers'].values():snapshot(pin)
  for root in c['readRoots']:
   path=Path(root['path']).resolve(strict=True);s=path.stat()
   if str(path)!=root['realPath'] or (s.st_dev,s.st_ino)!=(root['device'],root['inode']):raise ValueError('PUBLIC_READ_ROOT_CHANGED')
  contract=load(c['helpers']['v29Environment']);facts=contract.environment_facts(dict(os.environ),os.getuid())
  if facts!=c['inspectedChildFacts'] or os.getcwd()!=str(B) or os.getuid()!=501:raise ValueError('CALLER_ENV_UID_CWD')
  budget=load(c['helpers']['budget']);capture=load(c['helpers']['capture']);observer=load(c['helpers']['observer']);Pipes=projected_class(c['helpers']['v23Caller'])
  if os.path.lexists(out):raise ValueError('CONSUMED_OR_UNKNOWN')
  phase='C00-publication';budget.guard(28672,effect=True);out.mkdir(mode=0o700)
  for path in [out,out.parent]:
   fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
   try:
    s=os.fstat(fd)
    if s.st_uid!=501 or stat.S_IMODE(s.st_mode)!=0o700:raise ValueError('PRIVATE_OUTPUT')
    os.fsync(fd)
   finally:os.close(fd)
  store=capture.Capture(out,dict(original=c['original'],binding=sha(gate_raw),purpose='source-free-sdk-inert-only'),lambda n:budget.guard(n,effect=True));first=[True]
  def clock():
   if first[0]:first[0]=False;return started
   return time.monotonic()
  def launch(argv,**kwargs):
   if argv!=c['command']['sandboxedChildArgv'] or kwargs['cwd']!=c['command']['childCwd'] or kwargs['env']!=ENV:raise ValueError('LAUNCH_LITERAL')
   handle=subprocess.Popen(argv,close_fds=True,**kwargs);holder.append(handle);return handle
  phase='P00-owned-observation';result,streams=observer.observe(store,launch=launch,pipes=Pipes,clock=clock,pause=time.sleep,monitor=lambda:budget.guard(),argv=c['command']['sandboxedChildArgv'],cwd=c['command']['childCwd'],environment=ENV)
  result.update(original=c['original'],originalPopenPID=holder[0].pid if holder else None,expectedTokenMatched=bytes(streams['stdout'])==c['command']['expectedStdout'].encode() and not streams['stderr'],scope='one-inert-sdk-under-unexecuted-until-selected-profile')
  store.record(dict(result,state='unknown'));store.close();elapsed=time.monotonic()-started;result['totalElapsedSeconds']=round(elapsed,6);result['observationOverrun']=elapsed>20
  result['controlVerdict']='inert-token-observed' if elapsed<=20 and result['state']=='original-completion-recorded' and result['exit']==0 and result['expectedTokenMatched'] and result['monitorAdmission'] and not store.failed else 'HOLD'
  if elapsed>20 or store.failed:result.update(state='unknown',controlVerdict='HOLD')
  budget.guard(8192,effect=True);write_fixed(out/'readback.json',encode(dict(result,state='unknown',controlVerdict='HOLD',deadlineVerdict='requires authoritative caller completion/elapsed')),8192)
 except BaseException as error:
  result.update(state='unknown',controlVerdict='HOLD',phase=phase,errorType=type(error).__name__,errno=getattr(error,'errno',None),relaunchAllowed=False)
 finally:
  if store:store.close()
 elapsed=time.monotonic()-started
 if elapsed>20:result.update(state='unknown',controlVerdict='HOLD',observationOverrun=True)
 result['totalElapsedSeconds']=round(elapsed,6);data=encode(result)
 if len(data)>8192:data=encode(dict(state='unknown',controlVerdict='HOLD',code='CALLER_OUTPUT_CAP',relaunchAllowed=False))
 print(data.decode());return 0 if result.get('controlVerdict')=='inert-token-observed' else 1
if __name__=='__main__':raise SystemExit(main())
