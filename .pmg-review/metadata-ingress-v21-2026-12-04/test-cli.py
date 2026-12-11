"""Direct original-caller CLI tests; no production entry invocation or HTTP dispatch."""
import hashlib,json,os,stat,subprocess,selectors,time,types
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v21-2026-12-04');B=W/'.pmg-review/metadata-ingress-v21-2026-12-04';SDK='/Library/Developer/CommandLineTools/usr/bin/python3';ENV={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'};ENTRY=B/'ingress.py';raw=ENTRY.read_bytes();sha=lambda v:hashlib.sha256(v).hexdigest();BASE=json.loads((B/'CONFIG.json').read_bytes());M=types.ModuleType('entry');M.__file__=str(ENTRY);exec(compile(raw,str(ENTRY),'exec'),M.__dict__);M.guard(32768,True)
root=P/'synthetic-cli';root.mkdir(mode=0o700);(root/'entry').mkdir(mode=0o700);(root/'cases').mkdir(mode=0o700);fixture=root/'entry/ingress.py';fixture.write_bytes(raw);assert sha(fixture.read_bytes())==sha(raw)
results=[]
def save(path,obj):
 data=(json.dumps(obj,sort_keys=True,indent=2)+'\n').encode();fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:assert os.write(fd,data)==len(data);os.fsync(fd)
 finally:os.close(fd)
def prepare(case):
 p=root/'cases'/case;p.mkdir(mode=0o755 if case=='prejournal' else 0o700);c=json.loads(json.dumps(BASE));c.update(argv=[SDK,'-I','-B',str(fixture),'--case',case],cwd=str(p),mode='synthetic',output=str(p/'metadata-actual'))
 if case=='schema':c['extra']='unsupported'
 if case=='command':c['argv'][-1]='other'
 if case=='history':c['history'][next(iter(c['history']))]='0'*64
 if case=='runtime':c['physical'][0]['sha256']='0'*64
 if case=='escape':c.update(mode='production',output=str(P/'metadata-actual'))
 save(p/'CONFIG.json',c);gate=dict(approved=True,executionSelected=True,reviewer='synthetic-only',selection='synthetic-future-only',originalInvocation=M.ORIGINAL,entrySHA256=sha(raw),configSHA256=sha((p/'CONFIG.json').read_bytes()))
 if case not in ('authority','short'):save(p/'execution-selection.json',gate)
 if case=='store':save(p/'metadata-actual.intent.json',{'synthetic':'prior unknown'})
 return p

def launch(case,p):
 M.guard(16384,True);argv=[SDK,'-I','-B',str(fixture),'--case',case]+(['--unexpected'] if case=='argv' else []);env=dict(ENV)
 if case=='env':env['PRIVATE_FIXTURE']='never-publish-this-value'
 if case=='env-missing':del env['LANG']
 if case=='env-wrong':env['LANG']='POSIX'
 if case=='added-hash':
  env['__CF_USER_TEXT_ENCODING']='0x%X:0x1:0x0'%os.getuid()
  assert sha(env['__CF_USER_TEXT_ENCODING'].encode())!='bfea86ae0b123713ac5b1af20b2dd4ead4f0bb81822ed654e80347e6fa420f3b' 
 cwd=str(root) if case=='cwd' else str(p)
 started=time.monotonic();proc=subprocess.Popen(argv,cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE);selector=selectors.DefaultSelector();buffers={'stdout':bytearray(),'stderr':bytearray()};observed=0;failure=None
 try:
  for name,pipe in [('stdout',proc.stdout),('stderr',proc.stderr)]:os.set_blocking(pipe.fileno(),False);selector.register(pipe,selectors.EVENT_READ,name)
  while time.monotonic()-started<20:
   for key,_ in selector.select(.05):
    value=os.read(key.fd,4096)
    if not value:selector.unregister(key.fileobj);key.fileobj.close();continue
    observed+=len(value)
    if observed>16384:raise ValueError('bounded caller stream overrun')
    buffers[key.data].extend(value)
   if proc.poll() is not None and not selector.get_map():break
  if proc.poll() is None or selector.get_map():raise TimeoutError('original caller deadline/streams unknown; no relaunch')
  exit_code=proc.wait(timeout=0)
 except BaseException as error:failure=type(error).__name__;exit_code=proc.poll()
 finally:
  for key in list(selector.get_map().values()):key.fileobj.close()
  selector.close()
  if proc.poll() is not None:exit_code=proc.wait(timeout=0)
 receipt=dict(argv=argv,cwd=cwd,environmentKeys=sorted(env),expectedEnvironment=ENV,originalCreatedPopenPID=proc.pid,originalHandleWaitObserved=proc.poll() is not None,exit=exit_code,elapsed=time.monotonic()-started,observedBytes=observed,stdoutBytes=len(buffers['stdout']),stderrBytes=len(buffers['stderr']),stdoutSHA256=sha(buffers['stdout']),stderrSHA256=sha(buffers['stderr']),callerError=failure,signalsSent=0)
 assert failure is None,receipt
 save(p/('caller-restart.json' if (p/'caller.json').exists() else 'caller.json'),receipt)
 for name,data in buffers.items():
  output=p/(name+('-restart' if (p/(name+'.txt')).exists() else '')+'.txt');fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
  try:os.write(fd,data);os.fsync(fd)
  finally:os.close(fd)
 result=json.loads(buffers['stdout']) if buffers['stdout'] else None
 assert b'never-publish-this-value' not in buffers['stdout'] and b'never-publish-this-value' not in buffers['stderr']
 assert not (P/'metadata-actual').exists() and not (P/'ingress.intent.json').exists() and not (B/'execution-selection.json').exists()
 return receipt,result

def status(p):
 v=json.loads((p/'ingress.status.bin').read_bytes().split(b'\n',1)[0]);assert sha(v['payload'].encode())==v['sha256'];return json.loads(v['payload'])

expected={'authority':'A20-authority','argv':'A10-literal-argv','schema':'C10-config-schema','command':'C10-config-schema','source':'S10-source-snapshots','history':'H10-history-evidence','runtime':'R10-runtime-CA','env':'E10-exact-environment','env-missing':'E10-exact-environment','env-wrong':'E10-exact-environment','added-hash':'E10-exact-environment','cwd':'E20-exact-cwd','store':'T10-store-contract','short':'A20-authority','escape':'C10-config-schema'}
# Allocate full-path fixtures first while retaining every prior output/reservation.
order=['ok','response-open','response-write','response-fsync','response-readback','http-terminal','terminal','crash','cwd','store','env','env-missing','env-wrong','added-hash','authority','argv','schema','command','source','history','runtime','zero','short','fsync','readback','slot','escape','prejournal']
for case in order:
 p=prepare(case);receipt,result=launch(case,p)
 if case=='ok':
  assert receipt['exit']==0 and result['state']=='publisher-metadata-candidate-only' and result['effectScope']=='synthetic-only',(case,result)
  assert json.loads((p/'fake-request.json').read_bytes())['fake'] is True and status(p)['step']=='Z10-terminal'
  facts=result['facts']['E10-exact-environment'];assert facts['actualKeyCount']==4 and facts['encodedUIDMatches'] and facts['numericFormatMatched'] and facts['addedValueSHA256']==BASE['childContract']['addedValueSHA256']
  inode=(p/'fake-request.json').stat().st_ino;second,out=launch(case,p);assert second['exit']==1 and out['state']=='unknown' and (p/'fake-request.json').stat().st_ino==inode
 elif case=='crash':
  assert receipt['exit']==86 and result is None and status(p)['step']=='X10-before-transport' and not (p/'fake-request.json').exists() and (p/'metadata-actual.intent.json').exists()
  second,out=launch(case,p);assert out['state']=='unknown' and not (p/'fake-request.json').exists()
 elif case in {'response-open','response-write','response-fsync','response-readback','http-terminal','terminal'}:
  assert receipt['exit']==1 and result['state']!='publisher-metadata-candidate-only' and (p/'fake-request.json').exists(),(case,result)
  inode=(p/'fake-request.json').stat().st_ino;second,out=launch(case,p);assert out['state']=='unknown' and (p/'fake-request.json').stat().st_ino==inode
 else:
  assert receipt['exit']==1 and result['state']=='unknown',(case,result)
  if case in expected:assert result['step']==expected[case],(case,result)
  assert not (p/'fake-request.json').exists()
  if case in ('zero','fsync','readback','slot','prejournal'):assert result['evidence']=='pre-journal unknown; no persistence promised'
  if case=='added-hash':
   facts=result['facts']['E10-exact-environment'];assert facts['actualKeyCount']==4 and facts['numericFormatMatched'] and facts['encodedUIDMatches'] and facts['addedValueSHA256']!=BASE['childContract']['addedValueSHA256']
 results.append(dict(case=case,passed=True,exit=receipt['exit'],step=result.get('step',result.get('phase')) if result else 'crash-after-durable-admission',nativeHTTP=False))
 print(json.dumps(dict(case=results[-1])),flush=True)
print(json.dumps(dict(passed=True,count=len(results),cases=results,productionEntrySHA256=sha(raw),fixtureEntrySHA256=sha(fixture.read_bytes()),wholeOriginalSDKCallers=len(list((P/'synthetic-cli/cases').glob('*/caller*.json'))),scope='Whole byte-identical private CLI via direct owned SDK Popen; exact three-key caller and exact four-key SDK child/hash/hex/UID contract. Real synthetic journal/store/fault/restart files; every transport is fake by fixed fixture location, production entry unselected and uninvoked.')))
