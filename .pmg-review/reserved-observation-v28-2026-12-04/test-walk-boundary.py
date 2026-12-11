"""Only the final walk-denial splice; no earlier fixture or original is replayed."""
import copy,hashlib,json,os,types
from pathlib import Path
B=Path(__file__).absolute().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v28-2026-12-04');sha=lambda body:hashlib.sha256(body).hexdigest()
def load(name):
 module=types.ModuleType(name);module.__file__=str(B/name);exec(compile((B/name).read_bytes(),str(B/name),'exec'),module.__dict__);return module
inventory=load('coherent-inventory.py');observer=load('reserved-observer.py');inventory.guard(16384);passed=[]
def case(name,fn):fn();passed.append(name)
def reject(fn,code):
 try:fn()
 except inventory.Hold as error:assert error.diagnostic['code']==code and error.diagnostic['pathSHA256'] is not None
 else:raise AssertionError(code)
root=P/'fixtures/composed'
def source_delta():
 previous=json.loads((P/'TEST-RESULTS.json').read_bytes());assert sha((P/'coherent-inventory.before-walk-denial.py').read_bytes())==previous['sourceHashes']['coherent-inventory.py']
 for name in ['reserved-capture.py','reserved-observer.py','test-correction.py']:assert sha((B/name).read_bytes())==previous['sourceHashes'][name]
 old=(P/'coherent-inventory.before-walk-denial.py').read_text();new=(B/'coherent-inventory.py').read_text();before=" for root in roots:\n  for directory,dirs,files in walk(root,followlinks=False):"
 after=" for root in roots:\n  try:root_info=Path(root).lstat()\n  except OSError:raise Hold('INVENTORY_ROOT_UNAVAILABLE','I10-root',root)\n  if not stat.S_ISDIR(root_info.st_mode):raise Hold('INVENTORY_ROOT_KIND','I10-root',root)\n  def denied(error):raise Hold('INVENTORY_WALK_UNAVAILABLE','I20-walk',getattr(error,'filename',None))\n  for directory,dirs,files in walk(root,followlinks=False,onerror=denied):"
 assert old.replace(before,after)==new
case('only-explicit-root-and-walk-error-splice-after-accepted23',source_delta)
def denied(root,*,followlinks,onerror):
 assert followlinks is False;onerror(PermissionError(13,'injected walk denial',str(root)));return []
case('denied-walk-explicit-membership-unknown-holds',lambda:reject(lambda:inventory.collect([root],set(),walk=denied),'INVENTORY_WALK_UNAVAILABLE'))
def root_refusals():
 reject(lambda:inventory.collect([P/'never-created-root'],set()),'INVENTORY_ROOT_UNAVAILABLE')
 reject(lambda:inventory.collect([P/'fixtures/publication/directory-link'],set()),'INVENTORY_ROOT_KIND')
case('missing-and-symlink-roots-never-become-absence-or-read-fallback',root_refusals)
def actual_rows():
 rows=inventory.collect([root,root],set());assert len(rows)==4 and sum(row['size'] for row in rows.values())==sum(path.lstat().st_size for path in root.iterdir())
case('final-single-pass-reads-existing-owned-receipt-layout',actual_rows)
clock=[0.0];counts=dict(launch=0,monitor=0,wait=0);stored=[]
class Memory:
 ready=True;failed=False;used=False
 def record(self,value):stored.append(copy.deepcopy(value))
 def capture(self,name,value):assert len(value)<=16384
class Process:
 def poll(self):return 0 if clock[0]>=.5 else None
 def wait(self,timeout):assert timeout==0;counts['wait']+=1;return 0
class Pipes:
 def __init__(self):self.pending=[('stdout',b'bounded-fake-stream')]
 def read(self,timeout):assert timeout==.05;clock[0]+=.5;return [self.pending.pop(0)] if self.pending else []
 def closed(self):return not self.pending
 def close(self):pass
def monitor():
 counts['monitor']+=1
 inventory.collect([root],set(),walk=denied if counts['monitor']==2 else os.walk)
def launch(argv,**kwargs):counts['launch']+=1;return process
process=Process();pipes=Pipes();before={p.name:sha(p.read_bytes()) for p in root.iterdir()}
def composed():
 result,streams=observer.observe(Memory(),launch=launch,pipes=lambda handle:pipes if handle is process else None,clock=lambda:clock[0],pause=lambda delta:None,monitor=monitor,argv=['fixed-fake-only'],cwd='/fixed',environment={})
 assert counts==dict(launch=1,monitor=2,wait=1) and result['state']=='original-completion-recorded' and result['effectDisposition']=='HOLD' and result['originalHandleReaped'] and result['captureComplete'] and bytes(streams['stdout'])==b'bounded-fake-stream'
 assert result['monitorFailure']['diagnostic']['code']=='INVENTORY_WALK_UNAVAILABLE' and stored[-1]['state']=='unknown' and stored[-1]['exitAuthoritative']
 assert before=={p.name:sha(p.read_bytes()) for p in root.iterdir()}
case('composed-final-monitor-read-denial-preserves-fake-owned-exit-without-io',composed)
result=dict(passed=len(passed),cases=passed,scope='Final walk-denial change only; real existing owned file reads, fake denied walk/process/pipe/clock, no new native child or HTTP',sourceHashes={name:sha((B/name).read_bytes()) for name in ['coherent-inventory.py','reserved-capture.py','reserved-observer.py','test-walk-boundary.py']},resources=inventory.guard())
data=json.dumps(result,sort_keys=True,separators=(',',':')).encode()+b'\n';inventory.guard(len(data));fd=os.open(P/'FINAL-WALK-TESTS.json',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
try:
 at=0
 while at<len(data):n=os.write(fd,data[at:]);assert n>0;at+=n
 os.fsync(fd);assert os.pread(fd,len(data)+1,0)==data
finally:os.close(fd)
fd=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
print(json.dumps(dict(passed=len(passed),resources=inventory.guard())))
