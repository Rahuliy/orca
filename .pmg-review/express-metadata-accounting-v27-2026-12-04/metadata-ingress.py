"""Inactive two-package metadata ingress; private fixtures have no real opener."""
import base64,hashlib,io,json,os,re,signal,stat,sys,types
from pathlib import Path
SDK='/Library/Developer/CommandLineTools/usr/bin/python3';SOURCE_SELECTION='msg_fc15b90dc7e8';PREFIX=None;ORIGINAL=None;OLD_ORIGINAL='d35770f5-d22f-47b5-a293-e040c19cd303'
ENV={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
SOURCE_NAMES=('selector.py','metadata-core.py','metadata-store.py','directory-publication.py','stage-budget.py')
PACKAGES={'core': {'name': '@types/express-serve-static-core', 'range': '^5.0.0', 'major': 5, 'slug': 'express-serve-static-core', 'url': 'https://registry.npmjs.org/@types%2Fexpress-serve-static-core', 'original': '9235dc37-0f6c-5b4d-8edd-4af9bd5a6702'}, 'static': {'name': '@types/serve-static', 'range': '^2', 'major': 2, 'slug': 'serve-static', 'url': 'https://registry.npmjs.org/@types%2Fserve-static', 'original': 'edd13b25-c7b4-5cc0-b65e-223d75be7cab'}}
CHILD_CONTRACT={'addedValueSHA256': 'bfea86ae0b123713ac5b1af20b2dd4ead4f0bb81822ed654e80347e6fa420f3b', 'childKeySetSHA256': '5bac7a27eebace0b99c15381a44da2f772e016b143196856652365241ee1186b', 'childKeys': ['LANG', 'LC_ALL', 'PATH', '__CF_USER_TEXT_ENCODING'], 'numericPattern': '0x([0-9a-fA-F]+):0x([0-9a-fA-F]+):0x([0-9a-fA-F]+)', 'uid': 501}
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
  guard(12288,None if fixture else PREFIX)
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
  fd=os.open(root/(PREFIX+'-ingress.intent.json'),os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
  try:
   self.stage='J11-intent-write';self.write(fd,data,'intent');self.stage='J12-intent-fsync';self.sync(fd,'intent');self.stage='J13-intent-readback'
   if self.readback(fd,len(data)+1,'intent')!=data:raise Stop('INTENT_READBACK')
   s=os.fstat(fd);n=(root/(PREFIX+'-ingress.intent.json')).lstat()
   if not stat.S_ISREG(n.st_mode) or s.st_uid!=os.getuid() or s.st_nlink!=1 or (s.st_dev,s.st_ino)!=(n.st_dev,n.st_ino):raise Stop('INTENT_IDENTITY')
   directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
   self.stage='J14-intent-directory-fsync'
   try:os.fsync(directory)
   finally:os.close(directory)
  finally:os.close(fd)
  self.intent_confirmed=True;self.stage='J20-slot-open'
  try:
   if fixture and fault=='slot-open':raise OSError(13,'synthetic slot open')
   self.fd=os.open(root/(PREFIX+'-ingress.status.bin'),os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);self.identity=os.fstat(self.fd);self.stage='J21-slot-write';self.write(self.fd,b'\0'*8192,'slot');self.stage='J22-slot-fsync';self.sync(self.fd,'slot')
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
  r=self.root.lstat();s=(self.root/(PREFIX+'-ingress.status.bin')).lstat()
  if (r.st_dev,r.st_ino)!=(self.rootIdentity.st_dev,self.rootIdentity.st_ino) or not stat.S_ISREG(s.st_mode) or (s.st_dev,s.st_ino,s.st_size)!=(self.identity.st_dev,self.identity.st_ino,8192) or self.readback(self.fd,8192,'slot')!=block:raise Stop('STATUS_IDENTITY_READBACK')
 def close(self):
  if self.fd is not None:os.close(self.fd);self.fd=None
 @staticmethod
 def recover(*args):return dict(state='unknown',relaunchAllowed=False)

def identity(path=None):
 global PREFIX,ORIGINAL
 if len(sys.argv)<2 or sys.argv[1] not in PACKAGES:raise Stop('PACKAGE_UNSELECTED')
 PREFIX=sys.argv[1];ORIGINAL=PACKAGES[PREFIX]['original'];path=Path(__file__ if path is None else path).absolute()
 if path==B/'metadata-ingress.py':return P,False
 if path.name=='metadata-ingress.py' and path.parent.name=='source' and path.parent.parent.parent==P/'synthetic-cli' and re.fullmatch('[a-z0-9_-]{1,32}',path.parent.parent.name):return path.parent.parent,True
 raise Stop('ENTRY_LOCATION')
def expected_command(source,key):
 return dict(callerArgv=[SDK,'-I','-B',str(source/'metadata-caller.py'),key],argv=[SDK,'-I','-B',str(source/'metadata-ingress.py'),key],cwd=str(source),environment=dict(ENV),originalInvocation=PACKAGES[key]['original'],packageKey=key,outerDeadline=20,combinedCapture=16384)
def verify_contract(root,fixture,entry,key,checking=lambda ident:None):
 prefix=key+'-';checking('C10-command');command=document(read(root/('RUN-COMMAND-'+key+'.json'),8192))
 if command!=expected_command(entry.parent,key):raise Stop('LITERAL_COMMAND')
 checking('A20-authority');gate_bytes=read(root/(prefix+'execution-selection.json'),8192);gate=document(gate_bytes);review_bytes=read(root/(prefix+'independent-review.json'),8192);review=document(review_bytes)
 checking('C20-config');raw=read(root/('CONFIG-'+key+'.json'),32768);c=document(raw)
 if set(c)!={'mode','originalInvocation','package','sources','historyFileSHA256','runtime','contextPins','commandSHA256','childContract'} or c['mode']!=('synthetic' if fixture else 'production') or c['package']!=PACKAGES[key] or c['originalInvocation']!=PACKAGES[key]['original'] or c['childContract']!=CHILD_CONTRACT:raise Stop('CONFIG_SCHEMA')
 if c['commandSHA256']!=sha(read(root/('RUN-COMMAND-'+key+'.json'),8192)):raise Stop('COMMAND_HASH')
 checking('A20-authority')
 for authority in [review,gate]:
  if authority.get('approved') is not True or authority.get('reviewer') in (None,'','orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24'):raise Stop('INDEPENDENT_AUTHORITY')
  if authority.get('originalInvocation')!=PACKAGES[key]['original'] or authority.get('packageKey')!=key or authority.get('entrySHA256')!=sha(read(entry)) or authority.get('callerSHA256')!=sha(read(entry.parent/'metadata-caller.py')) or authority.get('configSHA256')!=sha(raw) or authority.get('commandSHA256')!=c['commandSHA256']:raise Stop('AUTHORITY_BINDING')
  if fixture and authority.get('reviewer')!='synthetic-only':raise Stop('FIXTURE_AUTHORITY')
 if gate.get('executionSelected') is not True or gate.get('selection') in (None,'',SOURCE_SELECTION) or gate.get('reviewSHA256')!=sha(review_bytes):raise Stop('EXECUTION_SELECTION')
 if fixture and gate.get('selection')!='synthetic-only':raise Stop('FIXTURE_SELECTION')
 checking('E10-environment')
 if set(os.environ)!=set(CHILD_CONTRACT['childKeys']) or any(os.environ.get(k)!=v for k,v in ENV.items()) or sha(encode(sorted(os.environ)))!=CHILD_CONTRACT['childKeySetSHA256']:raise Stop('EXACT_ENVIRONMENT')
 value=os.environ.get('__CF_USER_TEXT_ENCODING','');match=re.fullmatch(CHILD_CONTRACT['numericPattern'],value)
 if sha(value.encode())!=CHILD_CONTRACT['addedValueSHA256'] or not match or int(match.group(1),16)!=os.getuid() or os.getuid()!=501:raise Stop('EXACT_UID_VALUE_HASH')
 checking('E20-cwd')
 if os.getcwd()!=str(entry.parent):raise Stop('EXACT_CWD')
 checking('R10-runtime')
 if [x['path'] for x in c['runtime']]!=[SDK,'/private/etc/ssl/cert.pem']:raise Stop('RUNTIME_SET')
 for pin in c['runtime']:
  path=Path(pin['path']).resolve(strict=True);s=path.stat()
  if str(path)!=pin['realPath'] or (s.st_dev,s.st_ino,s.st_size)!=(pin['device'],pin['inode'],pin['bytes']) or sha(read(path,1048576))!=pin['sha256']:raise Stop('RUNTIME_IDENTITY')
 checking('H10-history');history_bytes=read(B/'HISTORY-PINS.json',1048576)
 if sha(history_bytes)!=c['historyFileSHA256']:raise Stop('HISTORY_MAP')
 for pin in document(history_bytes)['files']+c['contextPins']:
  path=Path(pin['path']);body=read(path,8388608)
  if len(body)!=pin['bytes'] or sha(body)!=pin['sha256']:raise Stop('HISTORY_OR_CONTEXT_CONTENT')
 checking('S10-helper-snapshots');snapshots={name:read(B/name,65536) for name in SOURCE_NAMES};hashes={name:sha(body) for name,body in snapshots.items()}
 if hashes!=c['sources'] or review.get('sourceMapSHA256')!=sha(encode(hashes)):raise Stop('HELPER_SNAPSHOT_HASH')
 return c,command,snapshots,sha(gate_bytes)
class Bundle:
 def __init__(self,root,fixture,key,snapshots,binding):self.root=root;self.fixture=fixture;self.key=key;self.snapshots=snapshots;self.binding=binding;self.modules={}
 def guard(self,extra=0):return guard(extra,None if self.fixture else self.key)
 def load(self,name):
  if name in self.modules:return self.modules[name]
  if name not in SOURCE_NAMES:raise Stop('UNSELECTED_HELPER')
  module=types.ModuleType(name);module.__file__=str(B/name);module.BOUND=self
  if name=='metadata-core.py':module.SELECTOR=self.load('selector.py')
  if name=='metadata-store.py':module.PUBLICATION=self.load('directory-publication.py')
  exec(compile(self.snapshots[name],module.__file__,'exec'),module.__dict__)
  if name=='directory-publication.py':module.PRIVATE_ROOT=self.root
  if name=='selector.py' and module.PACKAGES!=PACKAGES:raise Stop('SELECTOR_BINDING')
  self.modules[name]=module;return module
 def fixture_opener(self,key):
  if not self.fixture or key!=self.key:raise Stop('NO_PRODUCTION_INJECTION')
  spec=document(read(self.root/'fake-response.json',65536));body=base64.b64decode(spec['body'],validate=True)
  class Response:
   status=spec.get('status',200);url=spec.get('url',PACKAGES[key]['url']);headers=spec.get('headers',{'Content-Type':'application/json'})
   def __init__(self):self.data=io.BytesIO(body)
   def read(self,n):return self.data.read(n)
   def __enter__(self):return self
   def __exit__(self,*args):return False
  class Fake:
   def open(self,*args,**kwargs):return Response()
  return Fake()
def main():
 journal=None;store=None;step='J00-pre-entry';result=dict(state='unknown',relaunchAllowed=False)
 try:
  root,fixture=identity();result['originalInvocation']=ORIGINAL;result['packageKey']=PREFIX;journal=Journal.__new__(Journal);journal.__init__(root,fixture,None)
  step='A10-argv';journal.record(step,dict(state='checking'))
  if sys.argv[1:]!=[PREFIX]:raise Stop('LITERAL_ARGV')
  def checking(ident):
   nonlocal step
   step=ident;journal.record(step,dict(state='checking'))
  c,command,snapshots,binding=verify_contract(root,fixture,Path(__file__).absolute(),PREFIX,checking)
  step='T10-unused-output';journal.record(step,dict(state='checking'))
  output=root/('metadata-'+PREFIX)
  if os.path.lexists(output) or os.path.lexists(str(output)+'.intent.json'):raise Stop('ORIGINAL_CONSUMED')
  step='O10-original-caller';journal.record(step,dict(state='checking'));caller=document(read(root/(PREFIX+'-caller.intent.json'),4096))
  if caller.get('originalInvocation')!=ORIGINAL or caller.get('UID')!=501 or caller.get('launcherPID')!=os.getppid() or caller.get('argv')!=command['argv'] or caller.get('cwd')!=command['cwd'] or caller.get('environment')!=ENV or caller.get('callerSHA256')!=sha(read(Path(__file__).parent/'metadata-caller.py')):raise Stop('ORIGINAL_CALLER_ANCESTRY')
  step='X10-before-metadata';journal.record(step,dict(state='unknown',binding=binding));bundle=Bundle(root,fixture,PREFIX,snapshots,binding);store=bundle.load('metadata-store.py').Store(output,dict(originalInvocation=ORIGINAL,packageKey=PREFIX,binding=binding,fixtureOnly=fixture));observation=bundle.load('metadata-core.py').run(PREFIX,store,fixture);result.update(state=observation['state'],observation=observation,binding=binding,configSHA256=sha(read(root/('CONFIG-'+PREFIX+'.json'),32768)))
 except BaseException as error:
  rejecting=getattr(error,'step',None) or (getattr(journal,'stage',step) if not getattr(journal,'ready',False) else step);result.update(state='HOLD' if isinstance(error,Stop) else 'unknown',step=rejecting,rejectingStep=rejecting,code=error.code if isinstance(error,Stop) else 'EVIDENCE_OR_CONTRACT_HOLD',error=error_fields(error))
 finally:
  if store:store.close()
 try:
  if journal is None or not getattr(journal,'ready',False):result.update(state='unknown',persistence='prejournal-unavailable',intentConfirmed=bool(getattr(journal,'intent_confirmed',False)))
  else:journal.record('Z10-terminal',result)
 except BaseException as error:result.update(state='unknown',persistence='terminal-unconfirmed',terminalRejectingStep='Z10-terminal',terminalError=error_fields(error))
 finally:
  if journal:journal.close()
 payload=encode(result)
 if len(payload)>12288:result=dict(state='unknown',code='OUTPUT_CAP',relaunchAllowed=False,originalInvocation=ORIGINAL);payload=encode(result)
 print(payload.decode());return 0 if result.get('state')=='publisher-metadata-candidate-only' else 1
if __name__=='__main__':raise SystemExit(main())
