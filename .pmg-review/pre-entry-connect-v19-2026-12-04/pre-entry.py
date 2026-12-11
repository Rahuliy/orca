"""Source-only replacement ingress. Real execution requires a new exact independent gate."""
import hashlib,json,os,re,stat,sys,types
from pathlib import Path
B=Path(__file__).resolve().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v19-2026-12-04')
ORIGINAL='27fbb864-037f-490e-9923-0684202eaad8'
def sha(value):return hashlib.sha256(value).hexdigest()
def encode(value):return json.dumps(value,sort_keys=True,separators=(',',':')).encode()
def read(path,cap=65536):
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  before=os.fstat(fd)
  if not stat.S_ISREG(before.st_mode) or before.st_size>cap:raise ValueError('bounded regular input')
  value=os.read(fd,cap+1);after=os.fstat(fd);current=Path(path).lstat();key=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
  if len(value)!=before.st_size or not stat.S_ISREG(current.st_mode) or key(before)!=key(after) or key(before)!=key(current):raise ValueError('changed input')
  return value
 finally:os.close(fd)
def fields(error):
 clean=lambda v:v if isinstance(v,str) and re.fullmatch('[A-Za-z0-9_.-]{1,64}',v) else None
 filename=getattr(error,'filename',None);safe=str(filename)[:256] if filename and (str(filename).startswith(str(B)+'/') or str(filename).startswith(str(P)+'/')) else None
 return dict(name=clean(type(error).__name__),code=clean(getattr(error,'code',None)),errno=getattr(error,'errno',None) if isinstance(getattr(error,'errno',None),int) else None,syscall=clean(getattr(error,'syscall',None)),path=safe,pathSHA256=sha(str(filename).encode()) if filename else None)
class Journal:
 def __init__(self,root,original):
  self.root=Path(root);self.failed=False;self.fd=None;self.original=original;self.directoryIdentity=self.root.lstat()
  for path in (self.root,self.root.parent):
   fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY)
   try:
    s=os.fstat(fd)
    if path==self.root and (s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o700):raise ValueError('private existing anchor required')
    os.fsync(fd)
   finally:os.close(fd)
  intent=encode(dict(originalInvocation=original,state='unknown',relaunchAllowed=False,scope='pre-entry only; no private runtime directory yet'))
  fd=os.open(self.root/'pre-entry.intent.json',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
  try:
   self.write_all(fd,intent);os.fsync(fd)
   initial=os.fstat(fd);named=(self.root/'pre-entry.intent.json').lstat()
   if not stat.S_ISREG(named.st_mode) or initial.st_uid!=os.getuid() or initial.st_nlink!=1 or (initial.st_dev,initial.st_ino)!=(named.st_dev,named.st_ino):raise OSError('intent ownership')
   if os.pread(fd,len(intent)+1,0)!=intent:raise OSError('intent readback')
  finally:os.close(fd)
  self.sync()
  try:
   self.fd=os.open(self.root/'pre-entry.status.bin',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);self.identity=os.fstat(self.fd);self.write_all(self.fd,b'\0'*8192);os.fsync(self.fd);self.sync();self.record(dict(step='J00-exclusive-unknown',state='unknown'))
  except BaseException:self.close();raise
 def write_all(self,fd,data):
  done=0
  while done<len(data):
   n=os.pwrite(fd,data[done:],done)
   if n<=0:raise OSError('zero receipt write')
   done+=n
 def sync(self):
  fd=os.open(self.root,os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY)
  try:os.fsync(fd)
  finally:os.close(fd)
 def record(self,value):
  try:
   root=self.root.lstat()
   if not stat.S_ISDIR(root.st_mode) or (root.st_dev,root.st_ino)!=(self.directoryIdentity.st_dev,self.directoryIdentity.st_ino):raise OSError('journal anchor identity')
   data=encode(dict(value,originalInvocation=self.original,relaunchAllowed=False));envelope=encode(dict(sha256=sha(data),payload=data.decode()))
   if len(envelope)>8191:raise ValueError('pre-entry slot cap')
   block=envelope+b'\n'+b'\0'*(8191-len(envelope));self.write_all(self.fd,block);os.fsync(self.fd);s=(self.root/'pre-entry.status.bin').lstat()
   if not stat.S_ISREG(s.st_mode) or (s.st_dev,s.st_ino,s.st_size)!=(self.identity.st_dev,self.identity.st_ino,8192) or os.pread(self.fd,8192,0)!=block:raise OSError('slot identity/readback')
   return True
  except BaseException:self.failed=True;raise
 def close(self):
  if self.fd is not None:os.close(self.fd);self.fd=None
 @staticmethod
 def recover(*args):return dict(state='unknown',relaunchAllowed=False,reason='No original confirmed continuation; visible intent/status never authorize replay')
def run(root,original,checks,execute,journal_factory=Journal):
 journal=None;step='J00-exclusive-unknown';facts={};result=dict(state='unknown',step=step,relaunchAllowed=False)
 try:
  journal=journal_factory(root,original)
  for step,check in checks:
   journal.record(dict(step=step,state='checking',facts=facts));observed=check()
   if observed is not None:facts[step]=observed
   journal.record(dict(step=step,state='checked',facts=facts))
  step='P90-before-private-runtime-or-caller';journal.record(dict(step=step,state='authorized-original-continuation',facts=facts))
  if execute is None:raise ValueError('native continuation unselected')
  value=execute();result=dict(state='continuation-returned',step=step,continuation=value,facts=facts,relaunchAllowed=False);journal.record(result)
 except BaseException as error:
  if isinstance(getattr(error,'safeFacts',None),dict):facts[step]=error.safeFacts
  result=dict(state='unknown',step=step,error=fields(error),facts=facts,relaunchAllowed=False)
  if journal is not None:
   try:journal.record(result)
   except BaseException:result['evidence']='unknown; immutable pre-effect intent must HOLD'
  else:result['evidence']='journal initialization failed; no continuation'
 finally:
  if journal is not None:
   try:journal.close()
   except BaseException:result.update(state='unknown',evidence='close unknown')
 return result

def plan(reader=read,environment=None,cwd=None):
 context={};environment=dict(os.environ) if environment is None else environment;cwd=os.getcwd() if cwd is None else cwd
 def authority():
  gate=json.loads(reader(B/'worker-execution-selection.json',8192))
  if not gate.get('reviewApproved') or not gate.get('executionSelected') or gate.get('reviewer') in (None,'','orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24') or gate.get('selectionRef')=='msg_1bdbf7666a64' or gate.get('invocationId')!=ORIGINAL:raise ValueError('new independent original selection required')
  context['gate']=gate;return dict(gateSHA256=sha(reader(B/'worker-execution-selection.json',8192)))
 def config():
  raw=reader(B/'WORKER-CONFIG.json',32768)
  if sha(raw)!=context['gate']['configSHA256']:raise ValueError('reviewed config identity')
  context['config']=json.loads(raw);return dict(configSHA256=sha(raw),expectedEnvironmentKeys=sorted(context['config']['callerEnvironment']),expectedCwd=context['config']['cwd'])
 def source():
  c=context['config'];context['snapshots']={}
  for path,digest in c['sourcePins'].items():
   value=reader(Path(path))
   if sha(value)!=digest:raise ValueError('reviewed source identity')
   context['snapshots'][path]=value
  return dict(sourceMapSHA256=sha(encode(c['sourcePins'])),sourceCount=len(c['sourcePins']))
 def history():
  c=context['config'];rows=[]
  for path,digest in c['historyPins'].items():
   value=reader(Path(path),1048576)
   if sha(value)!=digest:raise ValueError('frozen history map identity')
   rows.append(dict(path=path,sha256=digest))
  checked=0;total=0
  for row in rows:
   doc=json.loads(reader(Path(row['path']),1048576));entries=doc if isinstance(doc,list) else doc.get('files',[])
   for entry in entries:
    target=Path(entry['path']) if isinstance(doc,list) else (Path(doc['roots'][entry['root']])/entry['path'] if 'roots' in doc else Path(doc['reportRoot'])/entry['path'])
    value=os.readlink(target).encode() if entry.get('kind')=='symlink' else reader(target,8388608)
    if len(value)!=entry['bytes'] or sha(value)!=entry['sha256']:raise ValueError('frozen historical source content')
    checked+=1;total+=len(value)
  return dict(historyPins=rows,checkedEntries=checked,checkedBytes=total)
 def runtime():
  observed=[]
  for pin in context['config']['physicalInputs']:
   path=Path(pin['path']).resolve(strict=True);s=path.stat();h=hashlib.sha256();count=0
   if str(path)!=pin['realPath'] or (s.st_dev,s.st_ino,s.st_size)!=(pin['device'],pin['inode'],pin['bytes']):raise ValueError('runtime physical identity')
   fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
   try:
    while True:
     value=os.read(fd,65536)
     if not value:break
     h.update(value);count+=len(value)
     if count>s.st_size:raise ValueError('runtime grew')
    if count!=s.st_size or os.fstat(fd).st_mtime_ns!=s.st_mtime_ns or h.hexdigest()!=pin['sha256']:raise ValueError('runtime content identity')
   finally:os.close(fd)
   observed.append(dict(path=pin['path'],sha256=pin['sha256']))
  return observed
 def expected_environment():
  expected=context['config']['callerEnvironment'];facts=dict(expectedKeys=sorted(expected),expectedSHA256=sha(encode(expected)),actualKeysSHA256=sha(encode(sorted(environment))),actualKeyCount=len(environment),matches=environment==expected)
  if not facts['matches']:
   error=ValueError('expected environment mismatch');error.safeFacts=facts;raise error
  return facts
 def expected_cwd():
  if cwd!=context['config']['cwd']:
   error=ValueError('expected cwd mismatch');error.safeFacts=dict(expected=context['config']['cwd'],actualSHA256=sha(cwd.encode()),matches=False);raise error
  return dict(expected=context['config']['cwd'],actualSHA256=sha(cwd.encode()),matches=True)
 checks=[('P10-authority',authority),('P20-config',config),('P30-source',source),('P40-history',history),('P50-runtime',runtime),('P60-environment',expected_environment),('P70-cwd',expected_cwd)]
 def execute():
  # Future exact review only: verified snapshot then original run_selected chain.
  path=B/'worker-loader.py';module=types.ModuleType('worker_loader');module.__file__=str(path);exec(compile(context['snapshots'][str(path)],str(path),'exec'),module.__dict__);modules=module.load(context['gate']['configSHA256']);modules['stage'].guard(524288)
  return module.run_selected('--outer',gate=context['gate'],modules=modules)
 return checks,execute,context
if __name__=='__main__':
 if sys.argv[1:]!=['--outer']:raise SystemExit('literal inactive pre-entry command required')
 checks,execute,context=plan();result=run(P,ORIGINAL,checks,execute);payload=json.dumps(result)
 if len(payload.encode())>16384:payload=json.dumps(dict(state='unknown',relaunchAllowed=False,evidence='bounded tool output refused'))
 print(payload);raise SystemExit(0 if result.get('state')=='continuation-returned' else 1)
