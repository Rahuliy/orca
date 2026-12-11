import json,hashlib,types,os
from pathlib import Path
from unittest.mock import patch
B=Path(__file__).resolve().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v19-2026-12-04');cases=[]
def load(n,bindings={}):
 m=types.ModuleType(n);m.__file__=str(B/n);m.__dict__.update(bindings);exec(compile((B/n).read_bytes(),m.__file__,'exec'),m.__dict__);return m
G=load('stage-budget.py');G.guard(524288);M=load('pre-entry.py');L=load('metadata-bootstrap.py');command=json.loads((B/'METADATA-COMMAND.json').read_bytes());c=json.loads((B/'WORKER-CONFIG.json').read_bytes())
def case(n,f):f();cases.append(dict(name=n,passed=True))
def metadata_reader(path,cap=65536):
 if Path(path).name=='metadata-independent-review.json':return json.dumps(dict(approved=True,reviewer='synthetic-independent-only',commandSHA256=hashlib.sha256((B/'METADATA-COMMAND.json').read_bytes()).hexdigest(),sourcePins=command['sourcePins'],loaderSHA256=command['loaderSHA256'],originalInvocation=command['invocationId'])).encode()
 return L.read(path,cap)
def valid_graph():
 selected,modules=L.load(metadata_reader);assert selected==command;assert modules['core'].URL==command['url'];assert not (P/'metadata-actual').exists() and not (P/'metadata-actual.intent.json').exists()
case('whole final metadata map, evidence, SDK/CA and literal selection verified with fake review reader only',valid_graph)
def drift():
 for changed in ['metadata-core.py','metadata-store.py','metadata-bootstrap.py']:
  def reader(path,cap=65536):return b'raise Exception("sentinel must never execute")' if Path(path).name==changed else metadata_reader(path,cap)
  try:L.load(reader);raise AssertionError('unverified helper executed')
  except ValueError:pass
 try:L.load();raise AssertionError('absent real review accepted')
 except FileNotFoundError:pass
case('tampered helper/loader and absent real review stop before request or candidate helper execution',drift)
def residual_guard():
 seen=[];fake=types.SimpleNamespace(resource_guard=lambda n:seen.append(n));store=load('metadata-store.py',dict(RECORDER=fake));obj=store.Store.__new__(store.Store);obj.recorder=types.SimpleNamespace(update=lambda value:True);obj.begin({'state':'unknown'});assert seen==[335872]
 obj.recorder.update=lambda value:False
 try:obj.begin({});raise AssertionError('unconfirmed request intent')
 except OSError:pass
case('new-stage remaining response262144+terminal8192+safety65536 guard and confirmed before-request receipt',residual_guard)
def full_history_runtime():
 gate=dict(reviewApproved=True,executionSelected=True,reviewer='synthetic-only',selectionRef='later-synthetic',invocationId=M.ORIGINAL,configSHA256=hashlib.sha256((B/'WORKER-CONFIG.json').read_bytes()).hexdigest())
 def reader(path,cap=65536):return json.dumps(gate).encode() if Path(path).name=='worker-execution-selection.json' else M.read(path,cap)
 checks,_,_=M.plan(reader,c['callerEnvironment'],c['cwd']);root=P/'boundary-final-history';root.mkdir(mode=0o700);calls=[];r=M.run(root,M.ORIGINAL,checks,lambda:calls.append('fake') or {'state':'fake-only'});assert r['state']=='continuation-returned',r;assert r['facts']['P40-history']['checkedEntries']==3164 and len(r['facts']['P50-runtime'])==3 and calls==['fake']
case('final pre-entry checks full prior list/both manifest schemas and actual static runtime hashes, fake continuation only',full_history_runtime)
assert not (B/'metadata-independent-review.json').exists() and not (B/'worker-execution-selection.json').exists() and not (P/'pre-entry.intent.json').exists()
print(json.dumps(dict(passed=True,count=len(cases),cases=cases,WorkerConfigSHA256=hashlib.sha256((B/'WORKER-CONFIG.json').read_bytes()).hexdigest(),metadataCommandSHA256=hashlib.sha256((B/'METADATA-COMMAND.json').read_bytes()).hexdigest(),resources=G.guard(524288),scope='Actual no-follow source/physical/evidence/history checks; fake authority/readers and fake continuation. Real named synthetic journal only; no native Worker or real HTTP invocation.')))
