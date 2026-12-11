import json,types,hashlib,os
from pathlib import Path
from unittest.mock import patch
B=Path(__file__).resolve().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v19-2026-12-04');M=types.ModuleType('boundary');M.__file__=str(B/'pre-entry.py');exec(compile((B/'pre-entry.py').read_bytes(),M.__file__,'exec'),M.__dict__);cases=[];root=P/'boundary-synthetic-2';root.mkdir(mode=0o700)
def case(name,fn):fn();cases.append(dict(name=name,passed=True))
def leaf(name):p=root/name;p.mkdir(mode=0o700);return p
def status(p):value=(p/'pre-entry.status.bin').read_bytes().split(b'\n',1)[0];value=json.loads(value);assert hashlib.sha256(value['payload'].encode()).hexdigest()==value['sha256'];return json.loads(value['payload'])
def correct():
 p=leaf('ordered');calls=[];r=M.run(p,'synthetic-original',[('P10-authority',lambda:{'approved':True}),('P60-environment',lambda:{'expectedKeys':['PATH','LANG'],'matches':True})],lambda:calls.append('one') or {'state':'fake-only'})
 assert r['state']=='continuation-returned' and calls==['one'] and status(p)['state']=='continuation-returned'
 assert M.run(p,'synthetic-original',[],lambda:calls.append('again'))['state']=='unknown' and calls==['one'];assert M.Journal.recover(p)['relaunchAllowed'] is False
case('exclusive durable real slot ordered fake continuation and restart unknown',correct)
for step in ['P10-authority','P20-config','P30-source','P40-history','P50-runtime','P60-environment','P70-cwd']:
 def failure(step=step):
  p=leaf(step);calls=[]
  def reject():raise OSError(1,'no secret diagnostics',str(B/'fixed-source'))
  r=M.run(p,'synthetic-original',[(step,reject)],lambda:calls.append(1));s=status(p);assert r['step']==step and not calls and s['step']==step and s['error']['errno']==1 and s['error']['syscall'] is None and 'no secret' not in json.dumps(s)
 case(step+' fixed error receipt precedes runtime/caller setup or fake effect',failure)
def failed_init():
 p=leaf('init-fsync');calls=[]
 with patch.object(M.os,'fsync',side_effect=OSError(5,'synthetic fsync')):r=M.run(p,'original',[],lambda:calls.append(1))
 assert r['state']=='unknown' and not calls and not (p/'pre-entry.status.bin').exists()
case('parent fsync failure before journal initialization leaves explicit unknown',failed_init)
def failed_update():
 p=leaf('update-fsync');calls=[]
 class Fault(M.Journal):
  def record(self,value):
   if value.get('step')=='P60-environment':
    with patch.object(M.os,'fsync',side_effect=OSError(5,'synthetic status fsync')):return super().record(value)
   return super().record(value)
 r=M.run(p,'original',[('P60-environment',lambda:None)],lambda:calls.append(1),Fault);assert r['state']=='unknown' and not calls and (p/'pre-entry.intent.json').exists()
case('post-intent status-fsync loss retains immutable unknown and forbids fake continuation',failed_update)
def short_write():
 p=leaf('zero-write');calls=[]
 with patch.object(M.os,'pwrite',return_value=0):r=M.run(p,'original',[],lambda:calls.append(1))
 assert r['state']=='unknown' and not calls
case('zero intent write cannot authorize continuation',short_write)
def readback():
 p=leaf('readback');calls=[]
 with patch.object(M.os,'pread',return_value=b'wrong'):r=M.run(p,'original',[],lambda:calls.append(1))
 assert r['state']=='unknown' and not calls
case('failed intent readback cannot authorize continuation',readback)
def caps():
 p=leaf('slot-cap');calls=[];r=M.run(p,'original',[('P20-config',lambda:{'x':'x'*9000})],lambda:calls.append(1));assert r['state']=='unknown' and not calls and (p/'pre-entry.intent.json').exists()
case('fixed preallocated slot bound consumes intent with unknown',caps)
def actual_plan():
 c=json.loads((B/'WORKER-CONFIG.json').read_bytes());gate=dict(reviewApproved=True,executionSelected=True,reviewer='synthetic-independent-root',selectionRef='synthetic-later-only',invocationId=M.ORIGINAL,configSHA256=hashlib.sha256((B/'WORKER-CONFIG.json').read_bytes()).hexdigest())
 def reader(path,cap=65536):return json.dumps(gate).encode() if Path(path).name=='worker-execution-selection.json' else M.read(path,cap)
 checks,_,_=M.plan(reader,environment=dict(c['callerEnvironment'],UNEXPECTED='synthetic-private-secret'),cwd=c['cwd']);selected=checks[:3]+[checks[5]];p=leaf('actual-check-environment');calls=[];r=M.run(p,M.ORIGINAL,selected,lambda:calls.append(1));s=status(p);assert s['step']=='P60-environment' and s['facts']['P60-environment']['matches'] is False and not calls and 'synthetic-private-secret' not in json.dumps(s)
 checks,_,_=M.plan(reader,environment=c['callerEnvironment'],cwd='synthetic-wrong-cwd');p=leaf('actual-check-cwd');r=M.run(p,M.ORIGINAL,checks[:3]+[checks[6]],None);assert status(p)['step']=='P70-cwd'
case('real authority/config/source checks with fake gate identify environment/cwd without raw unexpected values',actual_plan)
def absent_authority():
 p=leaf('authority-absent');calls=[];checks,_,_=M.plan();r=M.run(p,M.ORIGINAL,checks,lambda:calls.append(1));assert r['step']=='P10-authority' and not calls and status(p)['error']['name']=='FileNotFoundError'
case('absent actual authority is not bypassed',absent_authority)
assert not (B/'worker-execution-selection.json').exists() and not (P/'pre-entry.intent.json').exists()
print(json.dumps(dict(passed=True,count=len(cases),cases=cases,sourceSHA256=hashlib.sha256((B/'pre-entry.py').read_bytes()).hexdigest(),scope='Source-only real owned journal/fsync/readback failures and original-intent replay; all continuation effects fake. Synthetic gates exist only in reader memory; no native adapter, runtime directory or real journal created.')))
