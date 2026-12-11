"""Complete fixed binding with fake native handles; selected owned fixture I/O only."""
import copy,hashlib,json,os,types,unittest.mock
from pathlib import Path
B=Path(__file__).absolute().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v29-2026-12-04');sha=lambda value:hashlib.sha256(value).hexdigest();enc=lambda value:json.dumps(value,sort_keys=True,separators=(',',':')).encode()+b'\n'
def load(name):
 module=types.ModuleType(name);module.__file__=str(B/name);exec(compile((B/name).read_bytes(),str(B/name),'exec'),module.__dict__);return module
caller=load('caller.py');budget=load('stage-budget.py');base=json.loads((B/'CONFIG.json').read_bytes());command=json.loads((B/'COMMAND.json').read_bytes());rows=[];budget.guard(131072)
fixtures=P/'fixtures';fixtures.mkdir(mode=0o700);fd=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
def save(path,value):
 data=enc(value);budget.guard(len(data));fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:
  at=0
  while at<len(data):n=os.write(fd,data[at:]);assert n>0;at+=n
  os.fsync(fd);assert os.pread(fd,len(data)+1,0)==data
 finally:os.close(fd)
 fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
class Memory:
 def __init__(self,path,intent,admission):admission(28672);self.ready=True;self.failed=False;self.used=False;self.data=bytearray();self.records=[];self.intent=dict(intent,state='unknown');self.fail=False
 def record(self,value):
  if self.fail and value.get('ownedHandleObtained'):self.failed=True;raise PermissionError(13,'fake reserved storage denial')
  self.records.append(copy.deepcopy(value))
 def capture(self,name,value):assert len(self.data)+len(value)<=16384;self.data.extend(value)
 def close(self):pass
def fixture(name,change=None,bad_authority=False):
 root=fixtures/name;budget.guard(8192);root.mkdir(mode=0o700);fd=os.open(fixtures,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
 c=copy.deepcopy(base);c.update(mode='synthetic-only',original='fixture:'+name,outputRoot=str(root/'output'))
 if change:change(c)
 save(root/'CONFIG.json',c);raw=(root/'CONFIG.json').read_bytes();authority=dict(approved=True,reviewer='synthetic-only',scope='fixture-only',original=c['original'],configSHA256=sha(raw),callerSHA256=sha((B/'caller.py').read_bytes()),commandSHA256=base['commandSHA256'],profileSHA256=base['profileSHA256'],historySHA256=base['historySHA256'])
 if bad_authority:authority['reviewer']='untrusted'
 save(root/'authority.json',authority);return root
def execute(root,*,real=False,facts=None,monitorfail=False,deadline=False,flood=False,waitdenied=False,storage=False,live=False):
 clock=[0.0];count=dict(launch=0,monitor=0,wait=0);state={}
 class Process:
  def poll(self):return None if live else 0
  def wait(self,timeout):
   assert timeout==0;count['wait']+=1
   if waitdenied:raise PermissionError(13,'fake owned wait denial')
   return 0
 process=Process()
 class Pipes:
  def __init__(self):self.pending=[('stdout',command['expectedStdout'].encode())] if not flood else [('stdout',b'a'*8192),('stderr',b'b'*8193)]
  def read(self,timeout):clock[0]+=.5;return [self.pending.pop(0)] if self.pending else []
  def closed(self):return not self.pending and not live
  def close(self):pass
 channel=Pipes()
 def launch(argv,**kwargs):
  assert argv==command['childArgv'] and kwargs['cwd']==command['childCwd'] and kwargs['env']==command['suppliedEnvironment'];count['launch']+=1;assert count['launch']==1;return process
 def monitor():
  count['monitor']+=1
  if deadline and count['monitor']==1:clock[0]=20
  if monitorfail and count['monitor']==2:raise PermissionError(13,'fake post-launch monitor refusal')
 def factory(path,intent,admission):
  store=Memory(path,intent,admission);store.fail=storage;state['store']=store;return store
 result=caller.run_fixture(root,launch=launch,pipes=lambda handle:channel if handle is process else None,clock=lambda:clock[0],pause=lambda v:None,monitor=monitor,environment=copy.deepcopy(base['inspectedChildFacts']) if facts is None else facts,store_factory=None if real else factory)
 before={str(path.relative_to(root)):sha(path.read_bytes()) for path in root.rglob('*') if path.is_file()};again=caller.run_fixture(root,launch=launch,pipes=lambda h:channel,clock=lambda:clock[0],pause=lambda v:None,monitor=monitor,environment=base['inspectedChildFacts'],store_factory=None if real else factory)
 assert count['launch']<=1 and again['code']=='CONSUMED_OR_UNKNOWN' and before=={str(path.relative_to(root)):sha(path.read_bytes()) for path in root.rglob('*') if path.is_file()}
 return result,count,state
for mode in ['normal','monitor-after-launch']:
 root=fixture('real-'+mode);result,count,_=execute(root,real=True,monitorfail=mode!='normal');assert count['launch']==count['wait']==1 and result['exitAuthoritative'] and result['originalHandleReaped'] and result['captureComplete']
 assert result['controlVerdict']==('fixture-token-observed-only' if mode=='normal' else 'HOLD')
 envelope=json.loads((root/'output/status.bin').read_bytes().split(b'\n',1)[0]);payload=envelope['payload'].encode();assert sha(payload)==envelope['sha256'] and json.loads(payload)['state']=='unknown'
 rows.append(dict(name='whole-real-owned-fs-'+mode,passed=True,observations=result,scope='Real owned receipt I/O, fake process/pipe/clock/env attestation'))
changes=[('runtime',lambda c:c['runtime'].update(path='/wrong/runtime'),'RUNTIME_BINDING'),('path',lambda c:c.update(childCwd='/wrong/cwd'),'PATH_OR_ENV_BINDING'),('source',lambda c:c['sourcePins']['observer'].update(sha256='0'*64),'SOURCE_BINDING'),('profile',lambda c:c.update(profileSHA256='0'*64),'PROFILE_BINDING'),('history',lambda c:c.update(historySHA256='0'*64),'HISTORY_BINDING'),('child',lambda c:c['childArgv'].append('unselected-input'),'LITERAL_CHILD'),('environment',lambda c:c['environment'].update(HTTP_PROXY='forbidden'),'PATH_OR_ENV_BINDING')]
for name,change,code in changes:
 root=fixture('refuse-'+name,change);result,count,_=execute(root);assert count['launch']==0 and result['code']==code;rows.append(dict(name='whole-refuse-'+name,passed=True,code=code,launches=0))
root=fixture('refuse-authority',bad_authority=True);result,count,_=execute(root);assert count['launch']==0 and result['code']=='INDEPENDENT_AUTHORITY';rows.append(dict(name='whole-refuse-authority',passed=True))
for label,mutation in [('extra-key',lambda f:f['keys'].append('UNEXPECTED')),('missing-key',lambda f:f['keys'].remove('PATH')),('wrong-added-hash',lambda f:f.update(addedValueSHA256='0'*64)),('wrong-uid',lambda f:f.update(UID=502)),('wrong-encoded-uid',lambda f:f.update(encodedUIDMatches=False))]:
 facts=copy.deepcopy(base['inspectedChildFacts']);mutation(facts);root=fixture('env-'+label);result,count,_=execute(root,facts=facts);assert count['launch']==0 and result['code']=='ENV_ATTESTATION_HOLD';rows.append(dict(name='whole-environment-'+label,passed=True))
for label,kwargs in [('prelaunch-deadline',dict(deadline=True)),('flood',dict(flood=True)),('owned-wait-denial',dict(waitdenied=True)),('storage',dict(storage=True)),('observation-timeout',dict(live=True))]:
 root=fixture('stop-'+label);result,count,_=execute(root,**kwargs);assert result['state']=='unknown' and result.get('controlVerdict','HOLD')=='HOLD' and count['launch']==(0 if label=='prelaunch-deadline' else 1);rows.append(dict(name='whole-'+label,passed=True,observations=result))
def bad_base(path,cap=65536):
 value=original_read(path,cap);return value+b' ' if path==B/'CONFIG.json' else value
root=fixture('base-source-refusal');original_read=caller.read
with unittest.mock.patch.object(caller,'read',side_effect=bad_base):
 try:execute(root)
 except caller.Hold as error:assert error.code=='BASE_CONFIG_CHANGED'
 else:raise AssertionError('bad base source admitted')
assert not (root/'output').exists();rows.append(dict(name='base-hash-refuses-before-candidate-helper-execution',passed=True))
try:caller.main()
except SystemExit as error:assert str(error).startswith('NATIVE_BOUNDARY_UNQUALIFIED')
else:raise AssertionError('inactive CLI became native executor')
rows.append(dict(name='literal-native-cli-unavailable-without-missing-capability',passed=True))
capture_source=(Path(base['sourcePins']['v23Caller']['path'])).read_bytes();old_tree=__import__('ast').parse(capture_source);old_class=next(x for x in old_tree.body if isinstance(x,__import__('ast').ClassDef) and x.name=='Pipes');selected=caller.selected_pipes(base);assert selected.__name__=='Pipes';rows.append(dict(name='v23-pipes-verified-snapshot-projection-no-archive-entry',passed=True))
assert not (P/'native-actual').exists() and not (P/'independent-review.json').exists() and not (P/'execution-selection.json').exists()
result=dict(passed=len(rows),cases=rows,scope='Whole fixed fixture binding, runtime/source/profile/history/authority/environment gates, unused/private publication, original reserved capture. All process/OS-boundary/env observations are fake; only selected owned fixture I/O is real.',realSDKChildren=0,HTTPRequests=0,sourceHashes={f.name:sha(f.read_bytes()) for f in B.iterdir() if f.is_file()},resources=budget.guard(),nativeBlocker='No exact qualified SDK filesystem/IPC/egress runtime readset/profile or hard bounds on synchronous create/read/wait/persistence callbacks; fake success cannot select native execution')
save(P/'TEST-RESULTS.json',result);print(json.dumps(dict(passed=len(rows),resources=budget.guard())))
