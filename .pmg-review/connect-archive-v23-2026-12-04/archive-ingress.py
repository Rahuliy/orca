"""Inactive exact archive ingress; private literal fixtures cannot use real HTTP."""
import base64,hashlib,json,os,re,signal,stat,sys,types
from pathlib import Path
SDK='/Library/Developer/CommandLineTools/usr/bin/python3'
ORIGINAL='746eed42-48b6-47a2-9e7e-254999e1545d'
OLD_ORIGINAL='d35770f5-d22f-47b5-a293-e040c19cd303'
SOURCE_SELECTION='msg_1cceb68845d0'
SOURCE_NAMES=('archive-core.py','parser.py','legacy_policy.py','declaration-observation.py','stage-budget.py')
CHILD_CONTRACT={'childKeys':['LANG','LC_ALL','PATH','__CF_USER_TEXT_ENCODING'],'childKeySetSHA256':'5bac7a27eebace0b99c15381a44da2f772e016b143196856652365241ee1186b','addedValueSHA256':'bfea86ae0b123713ac5b1af20b2dd4ead4f0bb81822ed654e80347e6fa420f3b','uid':501,'numericPattern':r'0x([0-9a-fA-F]+):0x([0-9a-fA-F]+):0x([0-9a-fA-F]+)'}
ENV={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v23-2026-12-04';B=W/'.pmg-review/connect-archive-v23-2026-12-04'
def paths(root):
 return [Path(d)/n for d,ds,fs in os.walk(root,followlinks=False) for n in fs+[n for n in ds if (Path(d)/n).is_symlink()]]
def guard(extra=0,effect=False):
 roots=[R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,24)]+[W/'.pmg-review',R/'pmg-sdk-environment-original-probe-2026-12-04']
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
 if free<5375135956 or max((size(p) for p in allpaths),default=0)>8388608 or source>786432 or remaining<0 or own+extra+remaining>1310720 or projected>67108864:raise ValueError('RESOURCE_HOLD')
 return dict(transientMissingCharged=transient,free=free,cumulative=used,paths=len(allpaths),own=own,source=source,futureArchive=524288,actualArchiveDrawn=actual,remainingArchive=remaining,oldMetadataHeld=267488,outstandingWorker=524288,nativeHeadroom=8388608,relay=8192,projected=projected,aggregateCap=67108864)
class Stop(ValueError):
 def __init__(self,code,step=None):
  if not isinstance(code,str) or not re.fullmatch('[A-Z0-9_]{1,64}',code):raise ValueError('fixed error code required')
  super().__init__(code);self.code=code;self.step=step

def sha(v):return hashlib.sha256(v).hexdigest()
def encode(v):return json.dumps(v,sort_keys=True,separators=(',',':')).encode()
def reject_duplicates(pairs):
 d={}
 for k,v in pairs:
  if k in d:raise Stop('DUPLICATE_KEY')
  d[k]=v
 return d
def document(data):return json.loads(data,object_pairs_hook=reject_duplicates)
def read(path,cap=65536):
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  s=os.fstat(fd)
  if not stat.S_ISREG(s.st_mode) or s.st_size>cap:raise Stop('INPUT_BOUND')
  value=b''
  while True:
   part=os.read(fd,min(65536,cap+1-len(value)))
   if not part:break
   value+=part
   if len(value)>cap:raise Stop('INPUT_BOUND')
  key=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns);current=Path(path).lstat()
  if len(value)!=s.st_size or not stat.S_ISREG(current.st_mode) or key(s)!=key(os.fstat(fd)) or key(s)!=key(current):raise Stop('INPUT_CHANGED')
  return value
 finally:os.close(fd)
def error_fields(error):
 safe=lambda x:x if isinstance(x,str) and re.fullmatch('[A-Za-z0-9_.-]{1,64}',x) else None
 path=getattr(error,'filename',None)
 return dict(type=safe(type(error).__name__),code=safe(getattr(error,'code',None)) or 'CAUGHT_ERROR',errno=getattr(error,'errno',None) if isinstance(getattr(error,'errno',None),int) else None,syscall=safe(getattr(error,'syscall',None)),pathSHA256=sha(str(path).encode()) if path else None)
class Journal:
 def __init__(self,root,fixture=False,fault=None):
  self.root=root;self.fixture=fixture;self.fault=fault;self.fd=None;self.identity=None;self.ready=False;self.intent_confirmed=False;self.stage='J00-anchor';self.rootIdentity=root.lstat()
  guard(12288,not fixture)
  for d in (root,root.parent):
   fd=os.open(d,os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY)
   try:
    s=os.fstat(fd)
    if d==root and (s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o700):raise Stop('ANCHOR_IDENTITY')
    os.fsync(fd)
   finally:os.close(fd)
  data=encode(dict(originalInvocation=ORIGINAL,oldConsumedOriginal=OLD_ORIGINAL,state='unknown',relaunchAllowed=False,fixtureOnly=fixture))
  self.stage='J10-intent-open'
  if fixture and fault=='intent-open':raise OSError(13,'synthetic intent open')
  fd=os.open(root/'ingress.intent.json',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
  try:
   self.stage='J11-intent-write';self.write(fd,data,'intent');self.stage='J12-intent-fsync';self.sync(fd,'intent');self.stage='J13-intent-readback'
   if self.readback(fd,len(data)+1,'intent')!=data:raise Stop('INTENT_READBACK')
   s=os.fstat(fd);n=(root/'ingress.intent.json').lstat()
   if not stat.S_ISREG(n.st_mode) or s.st_uid!=os.getuid() or s.st_nlink!=1 or (s.st_dev,s.st_ino)!=(n.st_dev,n.st_ino):raise Stop('INTENT_IDENTITY')
   directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
   self.stage='J14-intent-directory-fsync'
   try:os.fsync(directory)
   finally:os.close(directory)
  finally:os.close(fd)
  self.intent_confirmed=True;self.stage='J20-slot-open'
  try:
   if fixture and fault=='slot-open':raise OSError(13,'synthetic slot open')
   self.fd=os.open(root/'ingress.status.bin',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);self.identity=os.fstat(self.fd);self.stage='J21-slot-write';self.write(self.fd,b'\0'*8192,'slot');self.stage='J22-slot-fsync';self.sync(self.fd,'slot')
   fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
   try:os.fsync(fd)
   finally:os.close(fd)
   self.stage='J23-slot-confirmation';self.record('J00-intent-reserved',{});self.ready=True
  except BaseException:self.close();raise
 def write(self,fd,data,phase):
  done=0
  while done<len(data):
   if self.fixture and ((self.fault=='intent-zero' and phase=='intent') or (self.fault=='slot-zero' and phase=='slot')):n=0
   else:n=os.pwrite(fd,data[done:done+3] if self.fixture and self.fault=='short' else data[done:],done)
   if n<=0:raise Stop('ZERO_WRITE')
   done+=n
 def sync(self,fd,phase):
  if self.fixture and ((self.fault=='intent-fsync' and phase=='intent') or (self.fault=='slot-fsync' and phase=='slot') or (self.fault=='terminal' and phase=='terminal')):raise OSError(5,'synthetic persistence')
  os.fsync(fd)
 def readback(self,fd,cap,phase):return b'wrong' if self.fixture and self.fault=='intent-readback' and phase=='intent' else os.pread(fd,cap,0)
 def record(self,step,value):
  data=encode(dict(value,originalInvocation=ORIGINAL,step=step,relaunchAllowed=False));envelope=encode(dict(payload=data.decode(),sha256=sha(data)))
  if len(envelope)>8191:raise Stop('STATUS_CAP')
  block=envelope+b'\n'+b'\0'*(8191-len(envelope));self.write(self.fd,block,'slot');self.sync(self.fd,'terminal' if step=='Z10-terminal' else 'slot')
  r=self.root.lstat();s=(self.root/'ingress.status.bin').lstat()
  if (r.st_dev,r.st_ino)!=(self.rootIdentity.st_dev,self.rootIdentity.st_ino) or not stat.S_ISREG(s.st_mode) or (s.st_dev,s.st_ino,s.st_size)!=(self.identity.st_dev,self.identity.st_ino,8192) or self.readback(self.fd,8192,'slot')!=block:raise Stop('STATUS_IDENTITY_READBACK')
 def close(self):
  if self.fd is not None:os.close(self.fd);self.fd=None
 @staticmethod
 def recover(*args):return dict(state='unknown',relaunchAllowed=False)

def location(path=None):
 path=Path(__file__ if path is None else path).absolute()
 if path==B/'archive-ingress.py':return P,False
 if path.name=='archive-ingress.py' and path.parent.name=='source' and path.parent.parent.parent==P/'synthetic-cli' and re.fullmatch('[a-z0-9_-]{1,32}',path.parent.parent.name):return path.parent.parent,True
 raise Stop('ENTRY_LOCATION')
def expected_command(source):
 return dict(callerArgv=[SDK,'-I','-B',str(source/'real-caller.py')],argv=[SDK,'-I','-B',str(source/'archive-ingress.py')],cwd=str(source),environment=ENV,originalInvocation=ORIGINAL,outerDeadline=20,combinedCapture=16384)
def verify_contract(root,fixture,entry,checking=lambda step:None):
 checking('C10-command');command=document(read(root/'RUN-COMMAND.json',8192))
 if command!=expected_command(entry.parent):raise Stop('LITERAL_COMMAND')
 checking('A20-authority');gate=document(read(root/'execution-selection.json',8192));review=document(read(root/'independent-review.json',8192))
 checking('C20-config');config_bytes=read(root/'CONFIG.json',32768);config=document(config_bytes)
 if set(config)!={'mode','originalInvocation','sources','historyFileSHA256','runtime','publisher','selection','commandSHA256','childContract'}:raise Stop('CONFIG_SCHEMA')
 if config['mode']!=('synthetic' if fixture else 'production') or config['originalInvocation']!=ORIGINAL or config['childContract']!=CHILD_CONTRACT:raise Stop('CONFIG_SCHEMA')
 if config['commandSHA256']!=sha(read(root/'RUN-COMMAND.json',8192)):raise Stop('COMMAND_HASH')
 checking('A20-authority')
 for value in (gate,review):
  if value.get('approved') is not True or value.get('reviewer') in ('',None,'orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24'):raise Stop('INDEPENDENT_AUTHORITY')
  if fixture and value.get('reviewer')!='synthetic-only':raise Stop('FIXTURE_AUTHORITY')
  if value.get('originalInvocation')!=ORIGINAL or value.get('entrySHA256')!=sha(read(entry)) or value.get('callerSHA256')!=sha(read(entry.parent/'real-caller.py')) or value.get('configSHA256')!=sha(config_bytes) or value.get('commandSHA256')!=config['commandSHA256']:raise Stop('AUTHORITY_BINDING')
 if gate.get('executionSelected') is not True or gate.get('selection') in ('',None,SOURCE_SELECTION) or gate.get('reviewSHA256')!=sha(read(root/'independent-review.json',8192)):raise Stop('EXECUTION_SELECTION')
 if fixture and gate.get('selection')!='synthetic-only':raise Stop('FIXTURE_SELECTION')
 checking('E10-environment')
 if set(os.environ)!=set(CHILD_CONTRACT['childKeys']) or any(os.environ.get(k)!=v for k,v in ENV.items()) or sha(encode(sorted(os.environ)))!=CHILD_CONTRACT['childKeySetSHA256']:raise Stop('EXACT_ENVIRONMENT')
 value=os.environ.get('__CF_USER_TEXT_ENCODING','');match=re.fullmatch(CHILD_CONTRACT['numericPattern'],value)
 if sha(value.encode())!=CHILD_CONTRACT['addedValueSHA256'] or not match or int(match.group(1),16)!=os.getuid() or os.getuid()!=501:raise Stop('EXACT_UID_VALUE_HASH')
 checking('E20-cwd')
 if os.getcwd()!=str(entry.parent):raise Stop('EXACT_CWD')
 checking('C30-package-selection')
 if config['selection']!={'package':'@types/connect','version':'3.4.33','url':'https://registry.npmjs.org/@types/connect/-/connect-3.4.33.tgz','sri':'sha512-2+FrkXY4zllzTNfJth7jOqEHC+enpLeGslEhpnTAkg21GkRrWV4SsAtqchtT4YS9/nODBU2/ZfsBY2X4J/dX7A==','compressedCap':32768,'outerCap':65536,'sourceOnlySelection':SOURCE_SELECTION}:raise Stop('PACKAGE_SELECTION')
 checking('R10-runtime')
 for pin in config['runtime']:
  path=Path(pin['path']).resolve(strict=True);s=path.stat()
  if str(path)!=pin['realPath'] or (s.st_dev,s.st_ino,s.st_size)!=(pin['device'],pin['inode'],pin['bytes']) or sha(read(path,1048576))!=pin['sha256']:raise Stop('RUNTIME_IDENTITY')
 if [pin['path'] for pin in config['runtime']]!=[SDK,'/private/etc/ssl/cert.pem']:raise Stop('RUNTIME_SET')
 checking('H10-history')
 history_bytes=read(B/'HISTORY-PINS.json',1048576)
 if sha(history_bytes)!=config['historyFileSHA256']:raise Stop('HISTORY_MAP')
 history=document(history_bytes)
 rows=list(history['files'])
 for reference in history['references']:
  body=read(Path(reference['path']),1048576)
  if sha(body)!=reference['sha256'] or len(body)!=reference['bytes']:raise Stop('HISTORY_REFERENCE')
  parsed=document(body)
  if reference['shape']=='rows':rows.extend(parsed)
  elif reference['shape']=='history':rows.extend(parsed['files'])
  elif reference['shape']=='manifest':rows.extend(dict(row,path=str(Path(parsed['roots'][row['root']])/row['path'])) for row in parsed['files'])
  else:raise Stop('HISTORY_SHAPE')
 if len(rows)>8192:raise Stop('HISTORY_ROW_CAP')
 for row in rows:
  path=Path(row['path'])
  if row['kind']=='symlink':
   if not stat.S_ISLNK(path.lstat().st_mode):raise Stop('HISTORY_LINK')
   body=os.readlink(path).encode()
  else:body=read(path,8388608)
  if len(body)!=row['bytes'] or sha(body)!=row['sha256']:raise Stop('HISTORY_CONTENT')
 checking('P10-publisher')
 for pin in config['publisher']['evidence']:
  path=Path(pin['path']);s=path.lstat();body=read(path,1048576)
  if not stat.S_ISREG(s.st_mode) or s.st_uid!=501 or s.st_nlink!=1 or (s.st_dev,s.st_ino,s.st_size)!=(pin['device'],pin['inode'],pin['bytes']) or sha(body)!=pin['sha256']:raise Stop('PUBLISHER_EVIDENCE')
 response=document(read(Path(config['publisher']['response']),262144));record=response['versions']['3.4.33']
 if response.get('name')!='@types/connect' or record.get('name')!='@types/connect' or record.get('version')!='3.4.33' or sha(encode(record))!=config['publisher']['recordSHA256'] or record['dist']['tarball']!=config['selection']['url'] or record['dist']['integrity']!=config['selection']['sri']:raise Stop('PUBLISHER_RECORD')
 checking('S10-helper-snapshots')
 snapshots={name:read(B/name,65536) for name in SOURCE_NAMES}
 hashes={name:sha(value) for name,value in snapshots.items()}
 if set(config['sources'])!=set(SOURCE_NAMES) or hashes!=config['sources'] or review.get('sourceMapSHA256')!=sha(encode(hashes)):raise Stop('HELPER_SNAPSHOT_HASH')
 return config,command,snapshots,sha(read(root/'execution-selection.json',8192))
class Bundle:
 def __init__(self,root,fixture,snapshots,binding):self.root=root;self.fixture=fixture;self.snapshots=snapshots;self.binding=binding;self.modules={};self.original=ORIGINAL
 def guard(self,extra=0):return guard(extra,not self.fixture)
 def load(self,name):
  if name in self.modules:return self.modules[name]
  if name not in SOURCE_NAMES:raise Stop('UNSELECTED_HELPER')
  m=types.ModuleType(name);m.__file__=str(B/name);m.BOUND=self
  if name=='parser.py':m.legacy=self.load('legacy_policy.py')
  if name=='archive-core.py':m.parser=self.load('parser.py')
  exec(compile(self.snapshots[name],m.__file__,'exec'),m.__dict__);self.modules[name]=m;return m
 def save(self,name,value):
  if name not in ('acquisition-intent.json','acquisition-terminal.json'):raise Stop('UNSELECTED_RECEIPT')
  b=encode(value)
  if len(b)>8192:raise Stop('RECEIPT_CAP')
  self.guard(len(b));fd=os.open(self.root/name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
  try:
   written=0
   while written<len(b):
    n=os.write(fd,b[written:])
    if n<=0:raise Stop('ZERO_RECEIPT_WRITE')
    written+=n
   os.fsync(fd);s=os.fstat(fd);current=(self.root/name).lstat();os.lseek(fd,0,os.SEEK_SET)
   if not stat.S_ISREG(current.st_mode) or s.st_nlink!=1 or s.st_uid!=501 or (s.st_dev,s.st_ino)!=(current.st_dev,current.st_ino) or os.read(fd,len(b)+1)!=b:raise Stop('RECEIPT_IDENTITY_READBACK')
  finally:os.close(fd)
  fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
  try:os.fsync(fd)
  finally:os.close(fd)
 def fixture_response(self):
  if not self.fixture:raise Stop('NO_PRODUCTION_INJECTION')
  return document(read(self.root/'fake-response.json',65536))
def main():
 journal=None;step='J00-pre-entry';result=dict(state='unknown',relaunchAllowed=False,originalInvocation=ORIGINAL)
 try:
  root,fixture=location();fault=root.name.removeprefix('fault-') if fixture and root.name.startswith('fault-') else None
  if fault not in (None,'intent-open','intent-zero','intent-fsync','intent-readback','slot-open','slot-zero','slot-fsync','terminal'):raise Stop('FIXTURE_FAULT_UNSELECTED')
  journal=Journal.__new__(Journal);journal.__init__(root,fixture,fault)
  step='A10-argv';journal.record(step,dict(state='checking'))
  if sys.argv[1:]:raise Stop('LITERAL_ARGV')
  step='V10-whole-contract';journal.record(step,dict(state='checking'))
  def checking(ident):
   nonlocal step
   step=ident;journal.record(step,dict(state='checking'))
  config,command,snapshots,binding=verify_contract(root,fixture,Path(__file__).absolute(),checking)
  step='T10-unused-outputs';journal.record(step,dict(state='checking',configSHA256=sha(read(root/'CONFIG.json',32768)),binding=binding))
  if any(os.path.lexists(root/n) for n in ['acquisition-intent.json','acquisition-terminal.json','actual-inspection']):raise Stop('ORIGINAL_CONSUMED')
  step='O10-original-caller';journal.record(step,dict(state='checking'))
  caller=document(read(root/'caller.intent.json',4096))
  if caller.get('originalInvocation')!=ORIGINAL or caller.get('UID')!=501 or caller.get('launcherPID')!=os.getppid() or caller.get('argv')!=command['argv'] or caller.get('cwd')!=command['cwd'] or caller.get('environment')!=ENV or caller.get('callerSHA256')!=sha(read(Path(__file__).parent/'real-caller.py')):raise Stop('ORIGINAL_CALLER_ANCESTRY')
  step='X10-before-transport';journal.record(step,dict(state='unknown',binding=binding))
  bundle=Bundle(root,fixture,snapshots,binding);observation=bundle.load('archive-core.py').execute(root,fixture)
  result.update(state=observation['state'],observation=observation,binding=binding,configSHA256=sha(read(root/'CONFIG.json',32768)))
 except BaseException as error:
  rejecting=getattr(error,'step',None) or (getattr(journal,'stage',step) if not getattr(journal,'ready',False) else step)
  result.update(state='HOLD',step=rejecting,rejectingStep=rejecting,code=error.code if isinstance(error,Stop) else 'EVIDENCE_OR_CONTRACT_HOLD',error=error_fields(error))
 try:
  if journal is None or not getattr(journal,'ready',False):result.update(state='unknown',persistence='prejournal-unavailable',intentConfirmed=bool(getattr(journal,'intent_confirmed',False)))
  else:journal.record('Z10-terminal',result)
 except BaseException as error:result.update(state='unknown',persistence='terminal-unconfirmed',terminalRejectingStep='Z10-terminal',terminalError=error_fields(error))
 finally:
  if journal:journal.close()
 payload=encode(result)
 if len(payload)>12288:result=dict(state='unknown',code='OUTPUT_CAP',relaunchAllowed=False,originalInvocation=ORIGINAL);payload=encode(result)
 print(payload.decode())
 return 0 if result.get('state')=='accepted-diagnostic' and len(payload)<=12288 else 1
if __name__=='__main__':raise SystemExit(main())
