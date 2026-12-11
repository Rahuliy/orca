import base64,gzip,hashlib,io,json,os,sys,types,unittest.mock
from pathlib import Path
B=Path(__file__).absolute().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v22-2026-12-04')
def module(n):
 m=types.ModuleType(n);m.__file__=str(B/n);exec(compile((B/n).read_bytes(),m.__file__,'exec'),m.__dict__);return m
entry=module('archive-ingress.py');caller=module('real-caller.py');budget=module('stage-budget.py');sha=lambda b:hashlib.sha256(b).hexdigest();rows=[]
def case(name,fn):budget.guard(32768);fn();rows.append(dict(name=name,passed=True))
def directory(name):
 p=P/'synthetic-final'/name;p.mkdir(mode=0o700,parents=True);return p
snaps={n:(B/n).read_bytes() for n in entry.SOURCE_NAMES}
def parse(root):return entry.Bundle(root,True,snaps,'synthetic-final').load('parser.py')
# Use the generated input from the earlier synthetic pass; no publisher archive is present.
body=(P/'synthetic-parser/success/actual-inspection/verified-input.tgz').read_bytes();sri='sha512-'+base64.b64encode(hashlib.sha512(body).digest()).decode()
def diagnostic():
 m=parse(directory('diagnostic'));raw=gzip.decompress(body);h=bytearray(raw[:512]);h[345:350]=b'\0junk';h[148:156]=b' '*8;h[148:156]=('%06o'%sum(h)).encode()+b'\0 ';mutated=bytes(h)+raw[512:];blob=gzip.compress(mutated,mtime=0);store=m.Store(m.P/'actual-inspection');r=m.inspect_offline(blob,'sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode(),store)
 d=r['test_driver_observation']['diagnostic'];assert d['field_id']=='ustar.name-prefix' and d['format_id']=='posix-ustar' and d['offending_absolute_byte_offset']==346 and d['member_name']=='connect/package.json' and d['precise_location_available'] and not m.inspection_success(r)
case('final-prefix-diagnostic-member-field-format-offset',diagnostic)
def race():
 m=parse(directory('target-race'));s=m.Store(m.P/'actual-inspection');foreign=b'foreign-target';(s.path/'verified-input.tgz').write_bytes(foreign);r=m.inspect_offline(body,sri,s)
 assert (s.path/'verified-input.tgz').read_bytes()==foreign and not r['test_driver_observation']['parser_started'] and not m.inspection_success(r)
case('exclusive-target-preserves-foreign-no-parser',race)
def partial_swap():
 m=parse(directory('partial-swap'));s=m.Store(m.P/'actual-inspection');original=m.os.link
 def swap(src,dst,**kw):
  os.rename(src,s.path/'original-owned-inode');Path(src).write_bytes(b'foreign-partial');return original(src,dst,**kw)
 with unittest.mock.patch.object(m.os,'link',side_effect=swap):r=m.inspect_offline(body,sri,s)
 assert (s.path/'.verified-input.partial').read_bytes()==b'foreign-partial' and (s.path/'original-owned-inode').read_bytes()==body and not r['test_driver_observation']['parser_started'] and not m.inspection_success(r)
case('partial-replacement-keeps-foreign-and-holds',partial_swap)
def transient():
 p=directory('budget')/'actual-inspection';p.mkdir(mode=0o700);f=p/'.verified-input.partial';f.write_bytes(b'x');before=budget.guard();original=Path.lstat;count=[0]
 def injected(path,*a,**kw):
  if path==f and count[0]==0:count[0]+=1;raise FileNotFoundError(2,'synthetic disappearance')
  return original(path,*a,**kw)
 with unittest.mock.patch.object(Path,'lstat',injected):observed=budget.guard()
 assert observed['transientMissingCharged']==32768 and observed['cumulative']==before['cumulative']+32767
 other=p/'unrecognized.partial';other.write_bytes(b'x')
 def denied(path,*a,**kw):
  if path==other:raise FileNotFoundError(2,'synthetic unfamiliar disappearance')
  return original(path,*a,**kw)
 with unittest.mock.patch.object(Path,'lstat',denied):
  try:budget.guard()
  except FileNotFoundError:pass
  else:raise AssertionError('unfamiliar disappearance was ignored')
case('exact-known-transient-full-cap-and-unfamiliar-hold',transient)
def early_fault():
 root=directory('caller-early');root.chmod(0o700);counter=[0]
 def forbidden(*a,**kw):counter[0]+=1;raise AssertionError('no launch')
 with unittest.mock.patch.object(caller,'local_root',return_value=(root,True,root/'source')),unittest.mock.patch.object(caller.subprocess,'Popen',side_effect=forbidden),unittest.mock.patch.object(sys,'argv',['private-caller']),unittest.mock.patch('sys.stdout',new_callable=io.StringIO) as output:code=caller.main()
 assert code!=0 and counter[0]==0 and json.loads(output.getvalue())['state']=='unknown' and (root/'caller.intent.json').exists()
 before=(root/'caller.intent.json').read_bytes()
 try:caller.Recorder(root,{},lambda extra=0:budget.guard(extra))
 except FileExistsError:pass
 else:raise AssertionError('restart rearmed intent')
 assert (root/'caller.intent.json').read_bytes()==before
case('early-missing-authority-durable-unknown-no-helper-or-launch',early_fault)
def storage_fault():
 root=directory('intent-fsync');root.chmod(0o700)
 with unittest.mock.patch.object(caller.os,'fsync',side_effect=OSError(5,'synthetic fsync')):
  try:caller.Recorder(root,{},lambda extra=0:budget.guard(extra))
  except OSError:pass
  else:raise AssertionError('fsync refusal admitted')
 assert not (root/'caller.status.bin').exists()
case('pre-effect-fsync-denial-no-claim-of-persistence',storage_fault)
class FakeProcess:
 pid=12345;stdout=None;stderr=None
 def __init__(self,alive=False):self.alive=alive;self.waited=False
 def poll(self):return None if self.alive else 0
 def wait(self,timeout=0):self.waited=True;return 0
class Pipe:
 def __init__(self,process):self.process=process
 def read(self,timeout):return [('stdout',b'x'*16385)]
 def closed(self):return False
 def close(self):pass
def observation(name,timeout=False):
 root=directory(name);root.chmod(0o700);caller.CHILD_CWD=root;r=caller.Recorder(root,dict(fakeProcess=True),lambda extra=0:budget.guard(extra));p=FakeProcess(timeout);ticks=iter([0,21,22,23]);clock=(lambda:next(ticks)) if timeout else (lambda:0)
 try:out,streams=caller.observe(r,launch=lambda *a,**k:p,pipes=Pipe,clock=clock,guard=lambda:budget.guard())
 finally:r.close()
 assert out['state']=='unknown' and not out['captureComplete'] and out['signalsSent']==0 and out['relaunchAllowed'] is False
 if timeout:assert not p.waited and not out['originalHandleReaped']
 else:assert p.waited and out['originalHandleReaped'] and out['seenBytes']==16385
case('fake-original-cap-loss-retains-exit-and-unknown',lambda:observation('caller-cap'))
case('fake-live-deadline-does-not-signal-or-infer-reaping',lambda:observation('caller-timeout',True))
result=dict(passed=len(rows),cases=rows,sources={n:sha((B/n).read_bytes()) for n in ['archive-ingress.py','real-caller.py','archive-core.py','parser.py','legacy_policy.py','declaration-observation.py','stage-budget.py']},scope='Real private filesystem and fake process/clock/signal/HTTP boundaries only; final parser diagnostic changed no acceptance; no native Worker or publisher archive',resources=budget.guard())
p=P/'FINAL-GUARD-TESTS.json';data=(json.dumps(result,sort_keys=True,indent=2)+'\n').encode();budget.guard(len(data));fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.write(fd,data);os.fsync(fd);os.close(fd);print(json.dumps(result))
