"""One inactive SDK-token binding; only private synthetic roots accept adapters."""
import ast,hashlib,json,os,re,stat,types
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v29-2026-12-04';B=W/'.pmg-review/sdk-inert-binding-v29-2026-12-04';ENV={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'}
CONFIG_SHA256='97428dfd34456cae835adac8db87dfa2509f877a59a475b0c3b643aef9ea4a29'
class Hold(ValueError):
 def __init__(self,code,step):self.code=code;self.step=step;super().__init__(code)
def sha(value):return hashlib.sha256(value).hexdigest()
def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':')).encode()
def read(path,cap=65536):
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  s=os.fstat(fd)
  if not stat.S_ISREG(s.st_mode) or s.st_size>cap:raise Hold('READ_BOUND','B00-read')
  data=b''
  while len(data)<=cap:
   part=os.read(fd,min(65536,cap+1-len(data)))
   if not part:break
   data+=part
  key=lambda q:(q.st_dev,q.st_ino,q.st_size,q.st_mtime_ns)
  if len(data)!=s.st_size or key(s)!=key(os.fstat(fd)) or key(s)!=key(Path(path).lstat()):raise Hold('READ_CHANGED','B00-read')
  return data
 finally:os.close(fd)
def snapshot(pin):
 path=Path(pin['path']).resolve(strict=True)
 if str(path)!=pin['realPath']:raise Hold('PHYSICAL_PATH','B10-runtime')
 data=read(path,8388608);s=path.lstat()
 if (s.st_dev,s.st_ino,len(data),sha(data))!=(pin['device'],pin['inode'],pin['bytes'],pin['sha256']):raise Hold('INPUT_IDENTITY','B10-runtime')
 return data
def module(pin):
 data=snapshot(pin);value=types.ModuleType('verified_component');value.__file__=pin['path'];exec(compile(data,pin['path'],'exec'),value.__dict__);return value
def environment_facts(environ,uid):
 value=environ.get('__CF_USER_TEXT_ENCODING','');match=re.fullmatch('0x([0-9a-fA-F]+):0x([0-9a-fA-F]+):0x([0-9a-fA-F]+)',value)
 return dict(keys=sorted(environ),keySetSHA256=sha(encoded(sorted(environ))),addedValueSHA256=sha(value.encode()),UID=uid,encodedUIDMatches=bool(match and int(match.group(1),16)==uid),supplied={key:environ.get(key) for key in ENV})
def verify(root,base,facts):
 raw=read(root/'CONFIG.json');c=json.loads(raw);command_raw=read(B/'COMMAND.json');command=json.loads(command_raw)
 if set(c)!=set(base):raise Hold('CONFIG_SCHEMA','B05-scope')
 if c.get('mode')!='synthetic-only' or c.get('original')!='fixture:'+root.name or c.get('outputRoot')!=str(root/'output'):raise Hold('FIXTURE_SCOPE','B05-scope')
 for name,code,step in [('runtime','RUNTIME_BINDING','B10-runtime'),('sourcePins','SOURCE_BINDING','B20-source'),('profileSHA256','PROFILE_BINDING','B30-profile'),('historySHA256','HISTORY_BINDING','B40-history'),('commandSHA256','COMMAND_BINDING','B50-command')]:
  if c.get(name)!=base[name]:raise Hold(code,step)
 if c.get('childCwd')!=command['childCwd'] or c.get('environment')!=ENV:raise Hold('PATH_OR_ENV_BINDING','B55-path-environment')
 if c.get('childArgv')!=command['childArgv'] or sha(command_raw)!=base['commandSHA256']:raise Hold('LITERAL_CHILD','B50-command')
 authority=json.loads(read(root/'authority.json'));expected=dict(approved=True,reviewer='synthetic-only',scope='fixture-only',original=c['original'],configSHA256=sha(raw),callerSHA256=sha(read(B/'caller.py')),commandSHA256=base['commandSHA256'],profileSHA256=base['profileSHA256'],historySHA256=base['historySHA256'])
 if authority!=expected:raise Hold('INDEPENDENT_AUTHORITY','B60-authority')
 snapshot(base['runtime'])
 for pin in base['sourcePins'].values():snapshot(pin)
 if sha(read(B/'PROFILE-REQUIREMENTS.json'))!=base['profileSHA256']:raise Hold('PROFILE_IDENTITY','B30-profile')
 if sha(read(B/'HISTORY.json'))!=base['historySHA256']:raise Hold('HISTORY_IDENTITY','B40-history')
 for pin in json.loads(read(B/'HISTORY.json'))['files']:snapshot(pin)
 if facts!=base['inspectedChildFacts']:raise Hold('ENV_ATTESTATION_HOLD','B70-environment')
 return c,command
def selected_pipes(base):
 data=snapshot(base['sourcePins']['v23Caller']);tree=ast.parse(data);node=next(value for value in tree.body if isinstance(value,ast.ClassDef) and value.name=='Pipes')
 namespace={'os':os,'selectors':__import__('selectors')};exec(compile(ast.Module(body=[node],type_ignores=[]),'<verified-v23-Pipes>','exec'),namespace);return namespace['Pipes']
def run_fixture(root,*,launch,pipes,clock,pause,monitor,environment,store_factory=None):
 root=Path(root);store=None;result=dict(state='unknown',relaunchAllowed=False,effects=0);step='B00-fixture-anchor'
 if root.parent!=P/'fixtures' or not re.fullmatch('[a-z0-9_-]{1,32}',root.name) or root.is_symlink():raise Hold('FIXTURE_ROOT','B00-fixture-anchor')
 s=root.lstat()
 if s.st_uid!=501 or stat.S_IMODE(s.st_mode)!=0o700:raise Hold('PRIVATE_ANCHOR','B00-fixture-anchor')
 base_bytes=read(B/'CONFIG.json')
 if sha(base_bytes)!=CONFIG_SHA256:raise Hold('BASE_CONFIG_CHANGED','B00-source-bootstrap')
 base=json.loads(base_bytes);capture=module(base['sourcePins']['capture']);observer=module(base['sourcePins']['observer']);budget=module(base['sourcePins']['budget'])
 try:
  step='C00-unused-output';output=root/'output'
  if os.path.lexists(output):raise Hold('CONSUMED_OR_UNKNOWN','C00-unused-output')
  budget.guard(28672);output.mkdir(mode=0o700)
  for path in [output,root]:fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
  store=(store_factory or capture.Capture)(output,dict(fixtureOnly=True,original='fixture:'+root.name),budget.guard)
  step='B05-binding';c,command=verify(root,base,environment);selected_pipes(base)
  result,streams=observer.observe(store,launch=launch,pipes=pipes,clock=clock,pause=pause,monitor=monitor,argv=command['childArgv'],cwd=command['childCwd'],environment=ENV)
  result['expectedTokenMatched']=bytes(streams['stdout'])==command['expectedStdout'].encode() and not streams['stderr'];result['observedScope']='fake-only'
  result['controlVerdict']='fixture-token-observed-only' if result['state']=='original-completion-recorded' and result['exit']==0 and result['expectedTokenMatched'] and result['monitorAdmission'] and result['persistenceConfirmed'] else 'HOLD'
  try:store.record(dict(result,state='unknown',step='V10-observations-before-token-verdict'))
  except BaseException:result.update(state='unknown',controlVerdict='HOLD',persistenceConfirmed=False)
  return result
 except BaseException as error:
  result.update(step=getattr(error,'step',step),code=getattr(error,'code','STORAGE_OR_CAPTURE_UNKNOWN'),errorType=type(error).__name__,errno=getattr(error,'errno',None));
  if store:
   try:store.record(result)
   except BaseException:result['persistenceConfirmed']=False
  return result
 finally:
  if store:
   store.close()
   if store.failed:result.update(state='unknown',controlVerdict='HOLD',persistenceConfirmed=False)
def main():
 # No gate or argument can convert this source-only CLI into an executor.
 raise SystemExit('NATIVE_BOUNDARY_UNQUALIFIED: exact SDK read/IPC/egress profile and bounded synchronous adapters are missing')
if __name__=='__main__':main()
