"""Exact SDK private ingress refusals and strict format diagnostics; no real HTTP."""
import copy,base64,gzip,hashlib,io,json,os,selectors,stat,subprocess,sys,time,types
from pathlib import Path
B=Path(__file__).absolute().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v23-2026-12-04');SDK='/Library/Developer/CommandLineTools/usr/bin/python3'
sha=lambda b:hashlib.sha256(b).hexdigest();encode=lambda x:json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def module(name,bindings=None):
 m=types.ModuleType(name);m.__file__=str(B/name);m.__dict__.update(bindings or {});exec(compile((B/name).read_bytes(),m.__file__,'exec'),m.__dict__);return m
entry=module('archive-ingress.py');budget=module('stage-budget.py');RESULTS=[]
def write(p,value):
 data=value if isinstance(value,bytes) else encode(value)+b'\n';budget.guard(len(data));fd=os.open(p,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:
  at=0
  while at<len(data):n=os.write(fd,data[at:]);assert n>0;at+=n
  os.fsync(fd);assert os.pread(fd,len(data)+1,0)==data
 finally:os.close(fd)
 fd=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
def private_dir(p):
 if not p.parent.exists():private_dir(p.parent)
 p.mkdir(mode=0o700);fd=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
def capture(argv,cwd,env,root,label):
 budget.guard(49152);write(root/(label+'-caller-intent.json'),dict(state='unknown',relaunchAllowed=False,argv=argv,cwd=str(cwd),environment=env,fixtureOnly=True))
 process=None;sel=None;out={'stdout':bytearray(),'stderr':bytearray()};started=time.monotonic();result=dict(exit=None,authoritativeExit=False,reaped=False,captureComplete=False,signalsSent=0,unknown=True)
 try:
  process=subprocess.Popen(argv,cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE);sel=selectors.DefaultSelector()
  for name,pipe in [('stdout',process.stdout),('stderr',process.stderr)]:os.set_blocking(pipe.fileno(),False);sel.register(pipe,selectors.EVENT_READ,name)
  while time.monotonic()-started<20:
   budget.guard()
   for key,_ in sel.select(.05):
    chunk=os.read(key.fd,4096)
    if not chunk:sel.unregister(key.fileobj);key.fileobj.close();continue
    if sum(len(x) for x in out.values())+len(chunk)>16384:raise ValueError('synthetic caller capture cap')
    out[key.data].extend(chunk)
   if process.poll() is not None and not sel.get_map():result['captureComplete']=True;break
  if process.poll() is not None:result.update(exit=process.wait(timeout=0),authoritativeExit=True,reaped=True)
  result['unknown']=not (result['captureComplete'] and result['authoritativeExit'] and result['reaped'])
 except BaseException as error:result['error']=dict(type=type(error).__name__,errno=getattr(error,'errno',None))
 finally:
  if sel:
   for key in list(sel.get_map().values()):key.fileobj.close()
   sel.close()
  if process and process.poll() is not None and not result['reaped']:result.update(exit=process.wait(timeout=0),authoritativeExit=True,reaped=True)
 result.update(seconds=round(time.monotonic()-started,6),stdout=bytes(out['stdout']).decode(),stderr=bytes(out['stderr']).decode(),stdoutSHA256=sha(out['stdout']),stderrSHA256=sha(out['stderr']),observedBytes=sum(len(x) for x in out.values()),pid=process.pid if process else None,fixtureOnly=True,relaunchAllowed=False)
 write(root/(label+'-caller-observation.json'),result)
 assert not result['unknown'] and result['authoritativeExit'] and result['reaped'] and not result['stderr'],result
 return result,json.loads(result['stdout'])
def checksum(h):h[148:156]=b' '*8;h[148:156]=('%06o'%sum(h)).encode()+b'\0 ';return bytes(h)
def tar_member(name,body=b'',magic=b'ustar\x0000',kind=b'0'):
 h=bytearray(512);h[:len(name)]=name;h[100:108]=b'0000644\0';h[108:116]=b'0000765\0';h[116:124]=b'0000024\0';h[124:136]=('%011o'%len(body)).encode()+b'\0';h[136:148]=b'00000000000\0';h[156:157]=kind;h[257:265]=magic
 return checksum(h)+body+b'\0'*((-len(body))%512)
DECL=b'import * as http from "http"; declare namespace connect { export type NextHandleFunction = (req: http.IncomingMessage, res: http.ServerResponse) => void; } export = connect;'
MANIFEST=encode(dict(name='@types/connect',version='3.4.33',types='index.d.ts',dependencies={'@types/node':'*'}))
RAW=tar_member(b'connect/',kind=b'5')+tar_member(b'connect/package.json',MANIFEST)+tar_member(b'connect/index.d.ts',DECL)+b'\0'*1024
snaps={n:(B/n).read_bytes() for n in entry.SOURCE_NAMES}
def fixture(name,change=None,caller=False):
 root=P/'synthetic-cli'/name;private_dir(root);source=root/'source';private_dir(source)
 write(source/'archive-ingress.py',(B/'archive-ingress.py').read_bytes());write(source/'real-caller.py',(B/'real-caller.py').read_bytes() if caller else b'# Bound identity only; this direct negative fixture never launches the caller.\n')
 command=copy.deepcopy(entry.expected_command(source));config=json.loads((P/'CONFIG.json').read_bytes());config['mode']='synthetic'
 if change=='command':command['environment']['LANG']='mismatch'
 config['commandSHA256']=sha(encode(command)+b'\n')
 if change=='config':del config['childContract']
 if change=='helper':config['sources']['parser.py']='0'*64
 if change=='history':config['historyFileSHA256']='0'*64
 if change=='runtime':config['runtime'][0]['sha256']='0'*64
 write(root/'RUN-COMMAND.json',command);write(root/'CONFIG.json',config)
 authority=dict(approved=True,reviewer='synthetic-only',originalInvocation=entry.ORIGINAL,entrySHA256=sha((source/'archive-ingress.py').read_bytes()),callerSHA256=sha((source/'real-caller.py').read_bytes()),configSHA256=sha((root/'CONFIG.json').read_bytes()),commandSHA256=sha((root/'RUN-COMMAND.json').read_bytes()),sourceMapSHA256=sha(encode(config['sources'])),evidence='Private fake-only SDK CLI correction fixture')
 write(root/'independent-review.json',authority);gate=dict(authority,executionSelected=True,selection='synthetic-only',reviewSHA256=sha((root/'independent-review.json').read_bytes()))
 if change=='authority':gate['approved']=False
 write(root/'execution-selection.json',gate)
 if caller:
  body=gzip.compress(RAW,mtime=0);write(root/'fake-response.json',dict(body=base64.b64encode(body).decode(),sri='sha512-'+base64.b64encode(hashlib.sha512(body).digest()).decode()))
 return root,source,command
cases=[('authority','A20-authority','INDEPENDENT_AUTHORITY'),('config','C20-config','CONFIG_SCHEMA'),('command','C10-command','LITERAL_COMMAND'),('helper','S10-helper-snapshots','HELPER_SNAPSHOT_HASH'),('history','H10-history','HISTORY_MAP'),('environment','E10-environment','EXACT_ENVIRONMENT'),('cwd','E20-cwd','EXACT_CWD'),('runtime','R10-runtime','RUNTIME_IDENTITY')]
for name,step,code in cases:
 existing=P/'synthetic-cli'/('reject-'+name)
 if (existing/'ASSERTED.json').exists():
  assert (existing/'source/archive-ingress.py').read_bytes()==(B/'archive-ingress.py').read_bytes()
  reused=json.loads((existing/'ASSERTED.json').read_bytes());assert reused['step']==step and reused['code']==code;reused['reusedOriginalExactSourceReceipt']=True;RESULTS.append(reused)
  if name=='authority':RESULTS.append(dict(name='repeat-consumed-original',requests=0,durableTerminalUnchanged=True,reusedOriginalExactSourceReceipt=True))
  continue
 root,source,command=fixture(('fixed-' if existing.exists() else 'reject-')+name,change=name);env=dict(entry.ENV)
 if name=='environment':env['UNEXPECTED']='synthetic-only'
 got,row=capture(command['argv'],root if name=='cwd' else source,env,root,'original')
 assert got['exit']==1 and row['state']=='HOLD' and row['code']==code and row['rejectingStep']==step,(name,row)
 assert 'NameError' not in got['stdout'] and 'NameError' not in got['stderr']
 envelope=json.loads((root/'ingress.status.bin').read_bytes().split(b'\n',1)[0]);assert sha(envelope['payload'].encode())==envelope['sha256'];terminal=json.loads(envelope['payload'])
 assert terminal==dict(row,step='Z10-terminal') and terminal['code']==code and terminal['rejectingStep']==step
 assert not any(os.path.lexists(root/n) for n in ['acquisition-intent.json','acquisition-terminal.json','actual-inspection'])
 RESULTS.append(dict(name=name,step=step,code=code,durableTerminalSHA256=sha((root/'ingress.status.bin').read_bytes()),requests=0,exit=got['exit']))
 write(root/'ASSERTED.json',RESULTS[-1])
 if name=='authority':
  old=(root/'ingress.status.bin').read_bytes();again,restart=capture(command['argv'],source,env,root,'restart')
  assert again['exit']==1 and restart['state']=='unknown' and restart['rejectingStep']=='J10-intent-open' and restart['error']['errno']==17 and (root/'ingress.status.bin').read_bytes()==old
  RESULTS.append(dict(name='repeat-consumed-original',requests=0,exit=again['exit'],durableTerminalUnchanged=True))
faults=[('intent-open','J10-intent-open','EVIDENCE_OR_CONTRACT_HOLD',False,13),('intent-zero','J11-intent-write','ZERO_WRITE',False,None),('intent-fsync','J12-intent-fsync','EVIDENCE_OR_CONTRACT_HOLD',False,5),('intent-readback','J13-intent-readback','INTENT_READBACK',False,None),('slot-open','J20-slot-open','EVIDENCE_OR_CONTRACT_HOLD',True,13),('slot-zero','J21-slot-write','ZERO_WRITE',True,None),('slot-fsync','J22-slot-fsync','EVIDENCE_OR_CONTRACT_HOLD',True,5)]
for fault,step,code,confirmed,errno in faults:
 root,source,command=fixture('fault-'+fault);got,row=capture(command['argv'],source,entry.ENV,root,'original')
 assert got['exit']==1 and row['state']=='unknown' and row['code']==code and row['rejectingStep']==step and row['intentConfirmed']==confirmed and row['error']['errno']==errno,(fault,row)
 assert row['persistence']=='prejournal-unavailable' and not (root/'acquisition-intent.json').exists() and 'NameError' not in got['stdout']
 RESULTS.append(dict(name=fault,step=step,code=code,intentConfirmed=confirmed,terminalConfirmed=False,requests=0,errno=errno));write(root/'ASSERTED.json',RESULTS[-1])
root,source,command=fixture('fault-terminal');got,row=capture(command['argv'],source,entry.ENV,root,'original')
assert got['exit']==1 and row['state']=='unknown' and row['persistence']=='terminal-unconfirmed' and row['terminalRejectingStep']=='Z10-terminal' and row['terminalError']['errno']==5 and not (root/'acquisition-intent.json').exists(),row
RESULTS.append(dict(name='terminal-fsync',terminalConfirmed=False,requests=0,errno=5,visibleSlotIsNotConfirmation=True));write(root/'ASSERTED.json',RESULTS[-1])
root,source,command=fixture('whole-caller-success',caller=True);got,row=capture(command['callerArgv'],source,entry.ENV,root,'outer')
assert got['exit']==0 and row['validation']['state']=='verified-original-diagnostic' and row['originalHandleReaped'] and row['captureComplete'],row
RESULTS.append(dict(name='whole-rebound-caller-generated-archive',exit=0,fakeHTTPRequests=1,remoteHTTPRequests=0,originalChildReaped=True));write(root/'ASSERTED.json',RESULTS[-1])
# Test the real policy and wrapper against all three exact magic/version views.
observer=module('declaration-observation.py');oldpolicy=types.ModuleType('oldpolicy');oldpolicy.BOUND=types.SimpleNamespace(load=lambda name:observer);oldpath=B.parent/'connect-archive-v22-2026-12-04/legacy_policy.py';exec(compile(oldpath.read_bytes(),str(oldpath),'exec'),oldpolicy.__dict__)
formats=[('posix',b'ustar\x0000','posix-ustar','ustar.name-prefix'),('gnu',b'ustar  \x00','gnu','gnu-extension-in-legacy-prefix-view'),('unknown-version',b'ustar\x00ZZ','legacy-admitted-unknown-version','unknown-format.legacy-prefix-view')]
for tag,magic,format_id,prefix_id in formats:
 baseline=tar_member(b'connect/',magic=magic,kind=b'5')+tar_member(b'connect/package.json',MANIFEST,magic)+tar_member(b'connect/index.d.ts',DECL,magic)+b'\0'*1024
 newpolicy=module('legacy_policy.py',dict(BOUND=types.SimpleNamespace(load=lambda name:observer)))
 assert oldpolicy.parse_verified_raw(baseline,b'',None)['package_claims']==newpolicy.parse_verified_raw(baseline,b'',None)['package_claims']
 for field,start,length,field_id in [('name',0,100,'tar.name'),('prefix',345,155,prefix_id),('link',157,100,'tar.link-name')]:
  header=bytearray(baseline[512:1024]);value=b'connect/package.json\0X' if field=='name' else b'\0X';header[start:start+length]=value+b'\0'*(length-len(value));header=checksum(header);raw=baseline[:512]+header+baseline[1024:];offset=512+start+len(value)-1
  for policy in [oldpolicy,newpolicy]:
   try:policy.parse_verified_raw(raw,b'',None)
   except ValueError:pass
   else:raise AssertionError('strict acceptance changed')
  root=P/'synthetic-format'/(tag+'-'+field);private_dir(root);bundle=entry.Bundle(root,True,snaps,'synthetic-format');parser=bundle.load('parser.py');store=parser.Store(root/'actual-inspection');blob=gzip.compress(raw,mtime=0);result=parser.inspect_offline(blob,'sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode(),store)
  d=result['test_driver_observation']['diagnostic'];assert d['code']=='strict-padding-after-nul' and d['format_id']==format_id and d['field_id']==field_id and d['header_offset']==512 and d['field_offset']==512+start and d['field_length']==length and d['offending_absolute_byte_offset']==offset and d['format_bytes_hex']==magic.hex() and d['observed_name_before_nul']=='connect/package.json',(tag,field,d)
  assert not parser.inspection_success(result) and result['durable_recovery']['state']=='recorded-hold'
  if tag!='posix':assert d['field_id']!='ustar.name-prefix'
  RESULTS.append(dict(name=tag+'-'+field,diagnostic=d,oldAndNewStrictRefuse=True,artifactRetained=True,requests=0));write(root/'ASSERTED.json',RESULTS[-1])
result=dict(passed=len(RESULTS),cases=RESULTS,sources={p.name:sha(p.read_bytes()) for p in B.iterdir() if p.is_file()},resources=budget.guard(),scope='Actual SDK callers only to private synthetic ingress/caller paths; fake-only transport; generated TAR format fixtures; real owned receipt files; no production entry/gate/GET',productionPathsAbsent=all(not os.path.lexists(P/n) for n in ['execution-selection.json','independent-review.json','caller.intent.json','ingress.intent.json','acquisition-intent.json','actual-inspection']))
write(P/'TEST-RESULTS.json',result);print(json.dumps(dict(passed=len(RESULTS),resources=budget.guard(),productionPathsAbsent=result['productionPathsAbsent'])))
