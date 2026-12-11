"""Syntax/identity/coupling only; no SBPL compiler, SDK child or native control."""
import ast,hashlib,json,os,struct,types
from pathlib import Path
B=Path(__file__).absolute().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v30-2026-12-04');sha=lambda value:hashlib.sha256(value).hexdigest()
def module(name):
 value=types.ModuleType(name);value.__file__=str(B/name);exec(compile((B/name).read_bytes(),str(B/name),'exec'),value.__dict__);return value
budget=module('stage-budget.py');macho=module('macho-static.py');budget.guard(16384);cases=[]
def case(name,fn):fn();cases.append(dict(name=name,passed=True))
config=json.loads((B/'CONFIG.json').read_bytes());command=json.loads((B/'COMMAND.json').read_bytes());profile=(B/'sdk-leaf.sb').read_text();parent=(B/'fixed-caller.py').read_bytes();tree=ast.parse(parent)
def balanced():
 depth=0;quoted=False;escaped=False
 for char in profile:
  if escaped:escaped=False;continue
  if quoted and char=='\\':escaped=True;continue
  if char=='"':quoted=not quoted;continue
  if not quoted:
   if char=='(':depth+=1
   if char==')':depth-=1
   assert depth>=0
 assert depth==0 and not quoted
case('profile-parentheses-and-strings-only-not-policy-compilation',balanced)
def permissions():
 assert profile.startswith('(version 1)\n(deny default)\n(deny network*)\n') and '(import ' not in profile and '/Users' not in profile
 assert not any(text in profile for text in ['allow network','allow mach','allow ipc','allow file-write'])
 for root in config['readRoots']:assert '(subpath '+json.dumps(root['realPath'])+')' in profile and root['uid']==0
case('deny-default-explicit-network-no-service-import-IPC-or-filesystem-write-grant',permissions)
def identity():
 for pin in [config['sdk'],config['sandbox'],config['profile']]+list(config['helpers'].values()):
  path=Path(pin['path']).resolve(strict=True);s=path.stat();assert str(path)==pin['realPath'] and (s.st_dev,s.st_ino,s.st_size)==(pin['device'],pin['inode'],pin['bytes']) and sha(path.read_bytes())==pin['sha256']
 for pin in config['namedInputs']:assert sha(Path(pin['path']).read_bytes())==pin['sha256']
case('physical-SDK-sandbox-profile-helper-and-named-input-identities',identity)
def literal():
 assert sha((B/'COMMAND.json').read_bytes())==config['commandSHA256'] and command==config['command']
 assert command['sandboxedChildArgv'][:8]==[config['sandbox']['path'],'-f',str(B/'sdk-leaf.sb'),config['sdk']['path'],'-I','-B','-S','-c']
 old=json.loads((Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action/.pmg-review/sdk-inert-binding-v29-2026-12-04')/'COMMAND.json').read_bytes())
 assert command['sandboxedChildArgv'][-1]==old['childArgv'][-1] and command['suppliedEnvironment']==old['suppliedEnvironment'] and command['expectedStdout']==old['expectedStdout']
 assert command['childCwd']==config['readRoots'][0]['realPath'] and command['inheritedDescriptors']['close_fds'] is True
 site=next(row for row in config['namedInputs'] if row['path'].endswith('/site.py'));text=Path(site['path']).read_text();assert 'unless the python interpreter was started with the -S flag' in text and 'if not sys.flags.no_site:' in text
case('literal-child-unchanged-SDK-token-with-documented-site-suppression-and-public-cwd',literal)
def syntax():
 compile(parent,str(B/'fixed-caller.py'),'exec');compile(command['sandboxedChildArgv'][-1],'<fixed-child-source>','exec')
 assert config['profileUnexecuted'] is True and config['requiresIndependentSelection'] is True
 calls=[node for node in ast.walk(tree) if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and isinstance(node.func.value,ast.Name) and node.func.value.id=='subprocess' and node.func.attr=='Popen'];assert len(calls)==1 and any(kw.arg=='close_fds' and isinstance(kw.value,ast.Constant) and kw.value.value is True for kw in calls[0].keywords)
 assert not any(isinstance(node,ast.Attribute) and node.attr in ['kill','terminate','killpg'] for node in ast.walk(tree))
case('Python-source-syntax-single-original-Popen-no-signals',syntax)
fn=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=='authority_matches');ns={};exec(compile(ast.Module(body=[fn],type_ignores=[]),'<source-only-authority-predicate>','exec'),ns);predicate=ns['authority_matches'];binding=dict(approved=True,original=config['original'],profileSHA256=config['profile']['sha256'])
def authority():
 approved=dict(binding,reviewer='orca_session_id:777fcd7b-688f-46cc-b327-925a60251175',scope='source-free-sdk-seatbelt-inert-only');assert predicate(approved,binding)
 for patch in [dict(reviewer='synthetic-only'),dict(scope='fixture-only'),dict(profileSHA256='0'*64),dict(original='wrong')]:assert not predicate(dict(approved,**patch),binding)
 assert 'SOURCE_SELECTION' in parent.decode() and "gate.get('executionSelected') is not True" in parent.decode()
case('synthetic-looking-authority-cannot-enable-production-binding',authority)
fixtures=P/'fixtures';fixtures.mkdir(mode=0o700);fd=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
name=b'/usr/lib/libSystem.B.dylib\0';size=(24+len(name)+7)//8*8;cmd=struct.pack('<6I',0xc,size,24,0,0,0)+name+b'\0'*(size-24-len(name));thin=struct.pack('<8I',0xfeedfacf,0x100000c,0,2,1,len(cmd),0,0)+cmd
def write(name,data):
 budget.guard(len(data));fd=os.open(fixtures/name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:assert os.write(fd,data)==len(data);os.fsync(fd)
 finally:os.close(fd)
 return fixtures/name
def thin_case():
 parsed=macho.inspect(write('thin.bin',thin));assert parsed['slices'][0]['imports']==[dict(command='0xc',name='/usr/lib/libSystem.B.dylib')] and not parsed['loadedOrExecuted']
case('static-thin-MachO-fixture-command-boundaries',thin_case)
def fat_case():
 fat=struct.pack('>2I',0xcafebabe,1)+struct.pack('>5I',0x100000c,0,32,len(thin),0)+b'\0'*4+thin;parsed=macho.inspect(write('fat.bin',fat));assert parsed['slices'][0]['offset']==32 and parsed['slices'][0]['cpu']==0x100000c
case('static-fat-MachO-fixture-slice-offsets',fat_case)
def short_case():
 try:macho.inspect(write('truncated.bin',thin[:40]))
 except ValueError as error:assert str(error) in ['MACHO_COMMAND_CAP','MACHO_BOUND']
 else:raise AssertionError('truncated Mach-O accepted')
case('truncated-static-input-refused-no-loader-fallback',short_case)
def no_effect():
 out=Path(config['outputRoot']);assert not os.path.lexists(out) and not os.path.lexists(config['reviewPath']) and not os.path.lexists(config['selectionPath']);r=budget.guard();assert r['fullProjection']==64777924 and r['inertControlSpent']==0 and r['inertControlRemaining']==65536 and r['coordinationFiles']==30 and r['coordinationBytes']==145627
case('unused-private-original-and-single-held-control-reserve',no_effect)
result=dict(passed=len(cases),cases=cases,scope='Static source/syntax/identity/data coupling, in-memory predicate and small private binary fixtures only; no policy compiler, SDK child, sandbox-exec or native control',kernelProof=False,sourceHashes={path.name:sha(path.read_bytes()) for path in B.iterdir() if path.is_file()},resources=budget.guard())
data=json.dumps(result,sort_keys=True,separators=(',',':')).encode()+b'\n';budget.guard(len(data));fd=os.open(P/'STATIC-CHECKS.json',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
try:
 at=0
 while at<len(data):n=os.write(fd,data[at:]);assert n>0;at+=n
 os.fsync(fd);assert os.pread(fd,len(data)+1,0)==data
finally:os.close(fd)
fd=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
print(json.dumps(dict(passed=len(cases),resources=budget.guard())))
