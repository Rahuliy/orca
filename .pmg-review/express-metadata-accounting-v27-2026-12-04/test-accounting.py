"""Only accounting/binding seam; no entry, transport, caller or native process runs."""
import ast,hashlib,json,os,types,unittest.mock
from pathlib import Path
B=Path(__file__).absolute().parent;W=B.parents[1];R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v27-2026-12-04'
sha=lambda value:hashlib.sha256(value).hexdigest()
rows=[]
def load(name):
 module=types.ModuleType(name);module.__file__=str(B/name)
 exec(compile((B/name).read_bytes(),str(B/name),'exec'),module.__dict__)
 return module
modules=[load(name) for name in ['stage-budget.py','metadata-caller.py','metadata-ingress.py']];budget=modules[0]
budget.guard(16384)
def case(name,fn):fn();rows.append(dict(name=name,passed=True))
def held(fn,code):
 try:fn()
 except ValueError as error:assert str(error)==code,(str(error),code)
 else:raise AssertionError('expected '+code)
functions=['paths','_checked','_coordination','_ledger','guard']
def seam(name):
 tree=ast.parse((B/name).read_bytes());selected=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name in functions or isinstance(node,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='COORDINATION_SHA256' for x in node.targets)]
 assert len(selected)==6
 return ast.dump(ast.Module(body=selected,type_ignores=[]),include_attributes=False)
def equality():assert len({seam(n) for n in ['stage-budget.py','metadata-caller.py','metadata-ingress.py']})==1
case('three-coupled-guard-ASTs-identical',equality)
pins=json.loads((B/'COORDINATION-PINS.json').read_bytes())['files'];coordinate={Path(x['path']) for x in pins};required=R/'pmg-combined-type-input-preparation-spec-2026-12-04.md'
def external():
 assert len(coordinate)==30 and sum(x['bytes'] for x in pins)==145627 and next(x for x in pins if x['path']==str(required))['bytes']==5591
 for module in modules:assert module._coordination()==coordinate
 measured=budget.guard();assert measured['coordinationFiles']==30 and measured['coordinationBytes']==145627
case('all-thirty-pinned-external-specs-including-required-5591-charged',external)
old=R/'pmg-native-fixed-action-v26-2026-12-04'/'old-source';new=P/'new-source';effect=P/'metadata-core'/'response.json';paths=[old,new,effect,required];sizes={old:623905,new:1024,effect:4096,required:5591};own={old,new,effect};newpaths={new,effect};free=5375135956
def ledger(values=sizes,allpaths=paths,extra=0,effect_arg=None):return budget._ledger(allpaths,own,newpaths,values,free,extra,effect_arg)
base=ledger()
def same_result():
 for module in modules:assert module._ledger(paths,own,newpaths,sizes,free)==base
case('three-coupled-guards-identical-fake-ledger-result',same_result)
def unique():
 result=ledger(allpaths=paths+[required,old,new]);assert result==base and result['countedPaths']==4
case('overlapping-root-pathnames-deduplicated-once',unique)
def hardlinks():
 alias=required.with_name('second-owned-path');data=dict(sizes);data[alias]=5591
 assert ledger(data,paths+[alias])['cumulative']==base['cumulative']+5591
case('distinct-hardlink-paths-remain-charged',hardlinks)
def symlink():
 link=P/'directory-link';data=dict(sizes);data[link]=115
 assert ledger(data,paths+[link])['cumulative']==base['cumulative']+115
case('directory-symlink-payload-remains-charged',symlink)
def growth():
 data=dict(sizes);data[required]+=17;result=ledger(data)
 assert result['cumulative']==base['cumulative']+17 and result['projectedWithWholePreparationAndBothEffects']==base['projectedWithWholePreparationAndBothEffects']+17
case('external-growth-charged-without-source-credit',growth)
def effect_once():
 data=dict(sizes);data[effect]+=4096;result=ledger(data)
 assert result['combinedSource']==base['combinedSource'] and result['successorSource']==base['successorSource'] and result['actualEffects']['core']==8192 and result['remainingEffects']['core']==524288-8192 and result['projectedWithWholePreparationAndBothEffects']==base['projectedWithWholePreparationAndBothEffects']
case('effect-bytes-never-also-source-or-second-reserve',effect_once)
def source_once():
 data=dict(sizes);data[new]+=17;result=ledger(data)
 assert result['combinedSource']==base['combinedSource']+17 and result['remainingSource']==base['remainingSource']-17 and result['remainingSuccessor']==base['remainingSuccessor']-17 and result['projectedWithWholePreparationAndBothEffects']==base['projectedWithWholePreparationAndBothEffects']
case('successor-source-draws-old-ceiling-and-nested-limit-once',source_once)
def reserves():
 expected=dict(sourceCap=786432,successorCap=155648,previousV25Carry=321438,oldArchive=478623,oldMetadata=267488,Worker=524288,native=8388608,relay=8192,globalCap=67108864)
 assert all(base[k]==v for k,v in expected.items()) and base['remainingEffects']['static']==524288
case('all-history-effect-Worker-native-relay-reserves-unchanged',reserves)
def global_boundary():
 data=dict(sizes);allpaths=list(paths);remaining=67108864-base['projectedWithWholePreparationAndBothEffects'];i=0
 while remaining:
  path=R/('fake-history-'+str(i));size=min(8388608,remaining);data[path]=size;allpaths.append(path);remaining-=size;i+=1
 assert ledger(data,allpaths)['projectedWithWholePreparationAndBothEffects']==67108864
 data[required]+=1;held(lambda:ledger(data,allpaths),'RESOURCE_HOLD')
case('global-equality-passes-one-external-byte-over-holds',global_boundary)
def cap_effect():
 data=dict(sizes);data[effect]=524288;assert ledger(data)['remainingEffects']['core']==0
 data[effect]+=1;held(lambda:ledger(data),'RESOURCE_HOLD')
case('full-effect-reservation-boundary-and-overflow',cap_effect)
def old_source():
 data=dict(sizes);data[old]=786432-data[new]+1
 held(lambda:ledger(data),'RESOURCE_HOLD')
case('old-source-ceiling-overflow-holds',old_source)
case('nested-correction-ceiling-overflow-holds',lambda:held(lambda:ledger(extra=base['remainingSuccessor']+1),'RESOURCE_HOLD'))
case('reserve-floor-one-byte-below-holds',lambda:held(lambda:budget._ledger(paths,own,newpaths,sizes,free-1),'RESOURCE_HOLD'))
case('unselected-effect-holds',lambda:held(lambda:ledger(effect_arg='other'),'RESOURCE_ARGUMENT'))
for kind in ['map','growth','replacement','denied','new-external']:
 def pin_fault(kind=kind):
  if kind=='new-external':
   with unittest.mock.patch.object(budget,'R',types.SimpleNamespace(glob=lambda pattern:coordinate|{R/'pmg-unselected-spec.md'})):held(budget._coordination,'COORDINATION_SET_CHANGED')
   return
  original=budget._checked;target=Path(pins[0]['path'])
  def read(path,cap):
   if kind=='map' and path==B/'COORDINATION-PINS.json':data,s=original(path,cap);return data+b' ',s
   if path==target:
    if kind=='denied':raise PermissionError(13,'injected')
    data,s=original(path,cap)
    if kind=='growth':return data+b'x',s
    if kind=='replacement':return data,types.SimpleNamespace(st_dev=s.st_dev,st_ino=s.st_ino+1)
   return original(path,cap)
  with unittest.mock.patch.object(budget,'_checked',side_effect=read):
   if kind=='denied':
    try:budget._coordination()
    except PermissionError as error:assert error.errno==13
    else:raise AssertionError('denial passed')
   else:held(budget._coordination,'COORDINATION_MAP_CHANGED' if kind=='map' else 'COORDINATION_IDENTITY_CHANGED')
 case('immutable-coordinate-'+kind+'-holds-before-any-effect',pin_fault)
def bindings():
 entry=modules[2];selector=load('selector.py');assert selector.PACKAGES==entry.PACKAGES
 for key in ['core','static']:
  raw=(P/('RUN-COMMAND-'+key+'.json')).read_bytes();command=json.loads(raw);config=json.loads((P/('CONFIG-'+key+'.json')).read_bytes())
  assert command==entry.expected_command(B,key) and config['package']==selector.PACKAGES[key] and config['originalInvocation']==command['originalInvocation'] and config['commandSHA256']==sha(raw)
  assert config['historyFileSHA256']==sha((B/'HISTORY-PINS.json').read_bytes())
  assert config['sources']=={n:sha((B/n).read_bytes()) for n in entry.SOURCE_NAMES}
  assert config['childContract']==entry.CHILD_CONTRACT and command['environment']==entry.ENV
  assert command['argv'][3]==str(B/'metadata-ingress.py') and command['callerArgv'][3]==str(B/'metadata-caller.py')
case('both-literal-commands-configs-helper-maps-and-child-contract-coupled',bindings)
assert len(rows)==22
result=dict(cases=rows,passed=len(rows),scope='Only changed accounting/source-binding seam; pure in-memory byte ledgers and injected read faults, real read-only pinned-file checks; no SDK child, Popen, HTTP or native compiler/control invocation',guardASTSHA256=sha(seam('stage-budget.py').encode()),sourceHashes={p.name:sha(p.read_bytes()) for p in B.iterdir() if p.is_file()},resources=budget.guard(),preservedPrior56='Reused frozen v26 TEST-RESULTS, not rerun')
data=json.dumps(result,sort_keys=True,separators=(',',':')).encode()+b'\n';budget.guard(len(data));fd=os.open(P/'ACCOUNTING-TESTS.json',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
try:
 at=0
 while at<len(data):n=os.write(fd,data[at:]);assert n>0;at+=n
 os.fsync(fd);assert os.pread(fd,len(data)+1,0)==data
finally:os.close(fd)
fd=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
print(json.dumps(dict(passed=len(rows),resultBytes=len(data),resources=budget.guard())))
