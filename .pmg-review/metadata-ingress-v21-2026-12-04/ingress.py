"""Inactive metadata ingress; fixture locations are permanently fake-transport-only."""
import base64,hashlib,io,json,os,re,signal,stat,sys,types
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v21-2026-12-04';B=W/'.pmg-review/metadata-ingress-v21-2026-12-04';SDK='/Library/Developer/CommandLineTools/usr/bin/python3';ORIGINAL='d35770f5-d22f-47b5-a293-e040c19cd303';OLD_ORIGINAL='8efaa0a4-d992-4389-babb-d32930e99649';URL='https://registry.npmjs.org/@types%2Fconnect'
INPUTS={'/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action/.pmg-review/pre-entry-connect-v19-2026-12-04/directory-publication.py': '68c0b4aa2d11fdf8045eab98d0dd1c0bbfc8e5d26fe0854ce83b31e0b4524775', '/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action/.pmg-review/pre-entry-connect-v19-2026-12-04/durable-recorder.py': '48b018d541b5af263549430e3432b74afa599bef776ddaf36a4872fecef28da6', '/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action/.pmg-review/pre-entry-connect-v19-2026-12-04/metadata-core.py': 'a93e38665be6a210d86c4d6252e90e4124dbb9789ca9fafeb2508369833fd8a4', '/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action/.pmg-review/pre-entry-connect-v19-2026-12-04/metadata-store.py': 'f3e1d71292cc44d244a615f6db043c90e57892fc73d14d25ea2bdb158809b073'}
HISTORY={'/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v19-2026-12-04/MANIFEST.json': 'cd280635a288bdcec4e8c918db4d9a327c600b6ff9890780a87fea5c4658c0a6', '/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v19-2026-12-04/ROOT-METADATA-REVIEW.md': '52126e4892e45c87164cf1c92bcc9ae40ede1a5714090e13d42979e475d6b2ba', '/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v18-2026-12-04/INPUT-INVENTORY.json': 'e716b3c7398e90c21899335a56a3e2395a5ba6d0f8e67ba71187f0876620fa6b', '/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v20-2026-12-04/MANIFEST.json': '59f836b220711b53724105b864a0e1c0928711d6fe033c93a149a45398cbbf20', '/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-sdk-environment-original-probe-2026-12-04/MANIFEST.json': '12042e1da5ca454ef9ff7190653b3a5c7d5c295770d951e7d97e5bcf85dd68ff', '/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-sdk-environment-original-probe-2026-12-04/keys.receipt.txt': '0d77db1ee4bb887add18d1aeab873c34fe5bcef75e069163ee8f49230d41e1d0', '/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-sdk-environment-original-probe-2026-12-04/keys.source.txt': 'bb047ec836ffb24cf7edc40118108c4fead21912eb7b6cc7feb2cc8b3190ab13', '/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-sdk-environment-original-probe-2026-12-04/uid.receipt.txt': 'ab8156fc8772f498675c970daa3f3dac82d3e038d7569eddfea473003546e3e6', '/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-sdk-environment-original-probe-2026-12-04/uid.source.txt': 'c2ae5c9d3a1050f45a1b544579ac7343cd276d0a90987b9aabf70c2910aff166'}
PHYSICAL=[{'bytes': 102352, 'device': 16777233, 'inode': 3133182, 'path': '/Library/Developer/CommandLineTools/usr/bin/python3', 'realPath': '/Library/Developer/CommandLineTools/Library/Frameworks/Python3.framework/Versions/3.9/bin/python3.9', 'sha256': '5c5950c62eee5fd227a67e4bdfcde81c9add59799bba0949635f3d5ba9661c26'}, {'bytes': 333483, 'device': 16777233, 'inode': 18016591, 'path': '/private/etc/ssl/cert.pem', 'realPath': '/private/etc/ssl/cert.pem', 'sha256': '9dae8d76e55cb08991f2b672d58999ea15560d910759c16b544f843bdffbb994'}]
CHILD_CONTRACT={'callerKeys': ['LANG', 'LC_ALL', 'PATH'], 'childKeys': ['LANG', 'LC_ALL', 'PATH', '__CF_USER_TEXT_ENCODING'], 'childKeySetSHA256': '5bac7a27eebace0b99c15381a44da2f772e016b143196856652365241ee1186b', 'addedKey': '__CF_USER_TEXT_ENCODING', 'addedValueSHA256': 'bfea86ae0b123713ac5b1af20b2dd4ead4f0bb81822ed654e80347e6fa420f3b', 'uid': 501, 'numericPattern': '0x([0-9a-fA-F]+):0x([0-9a-fA-F]+):0x([0-9a-fA-F]+)'}
CASES={'ok','authority','argv','schema','command','source','history','runtime','env','cwd','store','zero','short','fsync','readback','slot','terminal','crash','escape','prejournal','env-missing','env-wrong','added-hash','response-open','response-write','response-fsync','response-readback','http-terminal'}
class Stop(ValueError):
 def __init__(self,code,facts=None):self.code=code;self.facts=facts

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
def count(roots):
 return [s.st_size for root in roots for directory,dirs,files in os.walk(root,followlinks=False) for name in files+[n for n in dirs if (Path(directory)/n).is_symlink()] for s in [(Path(directory)/name).lstat()] if stat.S_ISREG(s.st_mode) or stat.S_ISLNK(s.st_mode)]
def guard(extra=0,fixture=False):
 roots=[R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,22)]+[W/'.pmg-review',R/'pmg-sdk-environment-original-probe-2026-12-04'];v=count(roots);used=sum(v)+sum(p.stat().st_size for p in R.glob('pmg-v*-*review-2026-12-04.*') if p.is_file() and not p.is_symlink());own=sum(count([P,B]));free=min(os.statvfs(p).f_bavail*os.statvfs(p).f_frsize for p in (W,P));future=524288 if fixture else 0
 if free<5375135956 or max(v,default=0)>8388608 or own+extra+future>2621440 or used+extra+future+524288+8388608+8192>67108864:raise Stop('RESOURCE_HOLD')
 return dict(free=free,cumulative=used,own=own,prospective=extra,futureMetadata=future,outstandingWorker=524288,nativeHeadroom=8388608)
def error_fields(error):
 safe=lambda x:x if isinstance(x,str) and re.fullmatch('[A-Za-z0-9_.-]{1,64}',x) else None
 path=getattr(error,'filename',None)
 return dict(type=safe(type(error).__name__),code=safe(getattr(error,'code',None)) or 'CAUGHT_ERROR',errno=getattr(error,'errno',None) if isinstance(getattr(error,'errno',None),int) else None,syscall=safe(getattr(error,'syscall',None)),pathSHA256=sha(str(path).encode()) if path else None)
class Journal:
 def __init__(self,root,fixture=False,fault=None):
  self.root=root;self.fixture=fixture;self.fault=fault;self.fd=None;self.identity=None;self.rootIdentity=root.lstat()
  guard(12288,fixture)
  for d in (root,root.parent):
   fd=os.open(d,os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY)
   try:
    s=os.fstat(fd)
    if d==root and (s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o700):raise Stop('ANCHOR_IDENTITY')
    os.fsync(fd)
   finally:os.close(fd)
  data=encode(dict(originalInvocation=ORIGINAL,oldConsumedOriginal=OLD_ORIGINAL,state='unknown',relaunchAllowed=False,fixtureOnly=fixture))
  fd=os.open(root/'ingress.intent.json',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
  try:
   self.write(fd,data,'intent');self.sync(fd,'intent')
   if self.readback(fd,len(data)+1,'intent')!=data:raise Stop('INTENT_READBACK')
   s=os.fstat(fd);n=(root/'ingress.intent.json').lstat()
   if not stat.S_ISREG(n.st_mode) or s.st_uid!=os.getuid() or s.st_nlink!=1 or (s.st_dev,s.st_ino)!=(n.st_dev,n.st_ino):raise Stop('INTENT_IDENTITY')
   directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
   try:os.fsync(directory)
   finally:os.close(directory)
  finally:os.close(fd)
  try:
   self.fd=os.open(root/'ingress.status.bin',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);self.identity=os.fstat(self.fd);self.write(self.fd,b'\0'*8192,'slot');os.fsync(self.fd)
   fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
   try:os.fsync(fd)
   finally:os.close(fd)
   self.record('J00-intent-reserved',{})
  except BaseException:self.close();raise
 def write(self,fd,data,phase):
  done=0
  while done<len(data):
   if self.fixture and self.fault=='zero' and phase=='intent':n=0
   else:n=os.pwrite(fd,data[done:done+3] if self.fixture and self.fault=='short' else data[done:],done)
   if n<=0:raise Stop('ZERO_WRITE')
   done+=n
 def sync(self,fd,phase):
  if self.fixture and ((self.fault=='fsync' and phase=='intent') or (self.fault=='slot' and phase=='slot') or (self.fault=='terminal' and phase=='terminal')):raise OSError(5,'synthetic persistence')
  os.fsync(fd)
 def readback(self,fd,cap,phase):return b'wrong' if self.fixture and self.fault=='readback' and phase=='intent' else os.pread(fd,cap,0)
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

def location():
 file=Path(__file__).resolve()
 if file==B/'ingress.py':return P,False,None
 if file==P/'synthetic-cli/entry/ingress.py' and len(sys.argv)>=3 and sys.argv[1]=='--case' and sys.argv[2] in CASES:return P/'synthetic-cli/cases'/sys.argv[2],True,sys.argv[2]
 raise Stop('ENTRY_LOCATION')
def main():
 journal=None;step='J00-journal';facts={};result=dict(state='unknown',relaunchAllowed=False);fixture=False
 try:
  root,fixture,case=location();journal=Journal(root,fixture,case)
  def checking(ident):
   nonlocal step
   step=ident;journal.record(step,dict(state='checking',facts=facts))
  checking('A10-literal-argv');args=['--case',case] if fixture else []
  if sys.argv[1:]!=args:raise Stop('ARGV_MISMATCH')
  checking('A20-authority');gate=document(read(root/'execution-selection.json',8192))
  if gate.get('approved') is not True or gate.get('executionSelected') is not True or gate.get('reviewer') in (None,'','orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24') or gate.get('selection')=='msg_0143be990734' or gate.get('originalInvocation')!=ORIGINAL or gate.get('entrySHA256')!=sha(read(Path(__file__))):raise Stop('AUTHORITY_MISMATCH')
  if fixture and gate.get('reviewer')!='synthetic-only':raise Stop('FIXTURE_AUTHORITY_ONLY')
  facts[step]=dict(authoritySHA256=sha(read(root/'execution-selection.json',8192)))
  checking('C10-config-schema');raw=read(root/'CONFIG.json',16384)
  if sha(raw)!=gate.get('configSHA256'):raise Stop('CONFIG_HASH')
  c=document(raw)
  keys={'argv','cwd','environment','url','cap','mode','sources','history','physical','output','originalInvocation','childContract'}
  if set(c)!=keys or c['mode']!=('synthetic' if fixture else 'production') or c['url']!=URL or c['cap']!=262144 or c['originalInvocation']!=ORIGINAL or c['childContract']!=CHILD_CONTRACT:raise Stop('CONFIG_SCHEMA')
  expected=[SDK,'-I','-B',str(Path(__file__).resolve())]+args
  if c['argv']!=expected:raise Stop('COMMAND_MISMATCH')
  facts[step]=dict(configSHA256=sha(raw),argvSHA256=sha(encode(expected)),expectedEnvironmentKeys=['LANG','LC_ALL','PATH'])
  checking('S10-source-snapshots')
  if c['sources']!=INPUTS:raise Stop('SOURCE_MAP_MISMATCH')
  snapshots={}
  for path,pin in INPUTS.items():
   value=read(Path(path))
   if fixture and case=='source':value=b'raise Exception("unverified helper must never execute")'
   if sha(value)!=pin:raise Stop('SOURCE_HASH_MISMATCH')
   snapshots[path]=value
  facts[step]=dict(sourceMapSHA256=sha(encode(INPUTS)))
  checking('H10-history-evidence')
  if c['history']!=HISTORY:raise Stop('HISTORY_MAP_MISMATCH')
  for path,pin in HISTORY.items():
   if sha(read(Path(path),1048576))!=pin:raise Stop('HISTORY_HASH_MISMATCH')
  facts[step]=dict(historyMapSHA256=sha(encode(HISTORY)))
  checking('R10-runtime-CA')
  if c['physical']!=PHYSICAL:raise Stop('RUNTIME_MAP_MISMATCH')
  for pin in PHYSICAL:
   path=Path(pin['path']).resolve(strict=True);s=path.stat();fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW);h=hashlib.sha256();counted=0
   try:
    if str(path)!=pin['realPath'] or not stat.S_ISREG(s.st_mode) or (s.st_dev,s.st_ino,s.st_size)!=(pin['device'],pin['inode'],pin['bytes']):raise Stop('RUNTIME_IDENTITY')
    while True:
     value=os.read(fd,65536)
     if not value:break
     counted+=len(value);h.update(value)
     if counted>s.st_size:raise Stop('RUNTIME_GREW')
    if counted!=s.st_size or os.fstat(fd).st_mtime_ns!=s.st_mtime_ns or h.hexdigest()!=pin['sha256']:raise Stop('RUNTIME_HASH')
   finally:os.close(fd)
  facts[step]=dict(physicalMapSHA256=sha(encode(PHYSICAL)))
  checking('E10-exact-environment');expected_env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
  key=CHILD_CONTRACT['addedKey'];value=os.environ.get(key,'');numeric=re.fullmatch(CHILD_CONTRACT['numericPattern'],value);key_digest=sha(encode(sorted(os.environ)))
  uid_matches=bool(numeric and int(numeric.group(1),16)==os.getuid()==CHILD_CONTRACT['uid']);value_digest=sha(value.encode())
  facts[step]=dict(callerKeys=sorted(expected_env),childExpectedKeys=CHILD_CONTRACT['childKeys'],actualKeyCount=len(os.environ),actualKeysSHA256=key_digest,requestedValuesPreserved=all(os.environ.get(k)==v for k,v in expected_env.items()),addedValueSHA256=value_digest,numericFormatMatched=bool(numeric),UID=os.getuid(),encodedUIDMatches=uid_matches)
  if c['environment']!=expected_env or set(os.environ)!=set(CHILD_CONTRACT['childKeys']) or key_digest!=CHILD_CONTRACT['childKeySetSHA256'] or not facts[step]['requestedValuesPreserved'] or value_digest!=CHILD_CONTRACT['addedValueSHA256'] or not uid_matches:raise Stop('ENVIRONMENT_MISMATCH')
  checking('E20-exact-cwd');facts[step]=dict(expectedSHA256=sha(c['cwd'].encode()),actualSHA256=sha(os.getcwd().encode()),matches=os.getcwd()==c['cwd'])
  if c['cwd']!=str(root if fixture else B) or os.getcwd()!=c['cwd']:raise Stop('CWD_MISMATCH')
  checking('T10-store-contract');output=root/'metadata-actual'
  if c['output']!=str(output) or os.path.lexists(output) or os.path.lexists(str(output)+'.intent.json'):raise Stop('STORE_CONTRACT')
  checking('L10-verified-helper-load')
  def module(name,bindings={}):
   path=next(p for p in INPUTS if Path(p).name==name);m=types.ModuleType(name);m.__file__=path;m.__dict__.update(bindings);exec(compile(snapshots[path],path,'exec'),m.__dict__);return m
  publication=module('directory-publication.py');publication.PRIVATE_ROOT=root
  stage=types.SimpleNamespace(guard=lambda extra=0:guard(extra,fixture));recorder=module('durable-recorder.py',dict(PUBLICATION=publication,STAGE=stage));store_module=module('metadata-store.py',dict(RECORDER=recorder));core=module('metadata-core.py')
  checking('T20-store-publication');store=store_module.Store(output,dict(invocationId=ORIGINAL,configSHA256=sha(raw),fixtureOnly=fixture),INPUTS[next(p for p in INPUTS if p.endswith('/metadata-core.py'))],sha(raw))
  try:
   checking('X10-before-transport')
   if fixture and case=='crash':os._exit(86)
   if fixture:
    # Fixture mode has no real opener dispatch, irrespective of config contents.
    class Response:
     status=200;url=URL;headers={'Content-Type':'application/json','Content-Encoding':'identity'}
     def __init__(self):
      row=dict(name='@types/connect',version='3.4.30',types='index.d.ts',dependencies={'@types/node':'*'},typeScriptVersion='3.8',dist=dict(tarball='https://registry.npmjs.org/@types/connect/-/connect-3.4.30.tgz',integrity='sha512-'+base64.b64encode(b'x'*64).decode()));self.buffer=io.BytesIO(encode(dict(name='@types/connect',versions={'3.4.30':row})))
     def read(self,n):return self.buffer.read(n)
     def __enter__(self):return self
     def __exit__(self,*args):return False
    class FakeOpener:
     def open(self,request,timeout):
      fd=os.open(root/'fake-request.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
      try:os.write(fd,encode(dict(fake=True,url=request.full_url,timeout=timeout)));os.fsync(fd)
      finally:os.close(fd)
      return Response()
    core.actual_opener=lambda:FakeOpener()
    if case in {'response-open','response-write','response-fsync','response-readback','http-terminal'}:
     original_persist=store.persist
     def faulty_persist(name,data,cap):
      target='http-terminal.json' if case=='http-terminal' else 'response.json'
      if name!=target:return original_persist(name,data,cap)
      old_open=os.open;old_fsync=os.fsync;old_pread=os.pread;old_write=store.recorder.write_all
      def fail(*args,**kwargs):raise OSError(5,'synthetic storage fault')
      try:
       if case=='response-open':
        def selected_open(path,*args,**kwargs):return fail() if str(path)==str(output/target) else old_open(path,*args,**kwargs)
        os.open=selected_open
       elif case=='response-write':store.recorder.write_all=fail
       elif case in {'response-fsync','http-terminal'}:os.fsync=fail
       elif case=='response-readback':os.pread=lambda *args,**kwargs:b'corrupt-synthetic-readback'
       return original_persist(name,data,cap)
      finally:os.open=old_open;os.fsync=old_fsync;os.pread=old_pread;store.recorder.write_all=old_write
     store.persist=faulty_persist
   observed=core.run_actual(store);result=dict(state=observed['state'],phase='transport-result',effectScope='synthetic-only' if fixture else 'selected-metadata-only',observation=observed,facts=facts,relaunchAllowed=False)
  finally:store.close()
  step='Z10-terminal';journal.record(step,result)
 except BaseException as error:
  result=dict(state='unknown',step=step,error=error_fields(error),facts=facts,relaunchAllowed=False,effectScope='synthetic-only' if fixture else 'inactive-or-selected-metadata-only')
  if journal is not None:
   try:journal.record('Z10-terminal',dict(result,rejectingStep=step))
   except BaseException:result['evidence']='unknown; durable intent never rearms'
  else:result['evidence']='pre-journal unknown; no persistence promised'
 finally:
  if journal is not None:
   try:journal.close()
   except BaseException:result.update(state='unknown',evidence='close unknown')
 payload=encode(result)
 if len(payload)>8192:payload=encode(dict(state='unknown',step=step,relaunchAllowed=False,evidence='tool output ceiling'))
 print(payload.decode());return 0 if result.get('state')=='publisher-metadata-candidate-only' else 1
if __name__=='__main__':raise SystemExit(main())
