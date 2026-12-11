"""Only the new v29 classification/publication binding; no child is launched."""
import hashlib,json,os,types
from pathlib import Path
B=Path(__file__).absolute().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v29-2026-12-04');W=B.parents[1];sha=lambda data:hashlib.sha256(data).hexdigest()
m=types.ModuleType('budget');exec(compile((B/'stage-budget.py').read_bytes(),str(B/'stage-budget.py'),'exec'),m.__dict__);before=m.guard(4096);i=m.inventory();root=P/'fixtures/registered-accounting';root.mkdir(mode=0o700);fd=os.open(root.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
allowed=i.roots()+[P];external=i.coordinate()|set(i.R.glob('pmg-v*-*review-2026-12-04.*'));first=i.collect(allowed,external);target=root/'reserved.bin';baseline=set(first)
assert i.registered_admission(first,baseline,{target:8},allowed,external,8)
fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);assert os.write(fd,b'bounded!')==8;os.fsync(fd);os.close(fd)
second=i.collect(allowed,external);assert i.registered_admission(second,baseline,{target:8},allowed,external,8)
fake_effects=1
after=m.guard();assert fake_effects==1 and after['cumulative']==before['cumulative']+8 and after['v29Source']==before['v29Source']+8 and after['v29Remaining']==before['v29Remaining']+4096-8 and after['fullProjection']==before['fullProjection']==64646852
assert after['controlSpent']==0 and after['controlRemaining']==65536 and after['old']['remaining']==before['old']['remaining'] and after['coordinationFiles']==30 and after['coordinationBytes']==145627
foreign=Path('/fixed-fake-foreign/control');bad=dict(second);bad[foreign]=dict(path=foreign,size=1)
try:i.classify(bad,allowed,external,dict(oldReport=i.OLD,new=[P,B],oldSource=[],oldNested=[]))
except i.Hold as error:assert error.diagnostic['code']=='MEMBERSHIP_OUTSIDE_ROOTS' and error.diagnostic['pathSHA256']==sha(os.fsencode(foreign))
else:raise AssertionError('outside membership admitted')
unknown=root/'unregistered'
try:i.registered_admission(dict(second,**{} )|{unknown:dict(path=unknown,size=1)},baseline,{target:8},allowed,external,8)
except i.Hold as error:assert error.diagnostic['code']=='UNREGISTERED_PUBLICATION'
else:raise AssertionError('unregistered publication admitted')
result=dict(passed=3,cases=['registered-eight-byte-publication-between-one-inventory-and-fake-effect-accounted-without-extra-credit','old-classifications-reserves-and-pinned30-preserved-with-unspent65536','genuine-outside-and-unregistered-publication-fixed-diagnostic-refusals'],scope='Owned8-byte filesystem fixture, fake effect counter only, no SDK/native/network',sourceHashes={'stage-budget.py':sha((B/'stage-budget.py').read_bytes()),'test-accounting.py':sha(Path(__file__).read_bytes())},resources=after)
data=json.dumps(result,sort_keys=True,separators=(',',':')).encode()+b'\n';m.guard(len(data));fd=os.open(P/'ACCOUNTING-TESTS.json',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
try:
 at=0
 while at<len(data):n=os.write(fd,data[at:]);assert n>0;at+=n
 os.fsync(fd);assert os.pread(fd,len(data)+1,0)==data
finally:os.close(fd)
fd=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
print(json.dumps(dict(passed=3,resources=m.guard())))
