import difflib
import hashlib
import json
import os
from pathlib import Path
import stat

W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action')
R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews')
P=R/'pmg-native-fixed-action-v10-2026-12-04'
B=Path(__file__).resolve().parent
ROOTS=[R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,11)]+[W/'.pmg-review']
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def measure(roots):
    rows=[]
    for root in roots:
        for d,_,files in os.walk(root,followlinks=False):
            for file in files:
                path=Path(d)/file;info=path.lstat()
                if stat.S_ISREG(info.st_mode):rows.append((str(path),info.st_size))
    return dict(bytes=sum(n for _,n in rows),files=len(rows),largest=max(rows,key=lambda row:row[1],default=(None,0)))
def guard(extra=0):
    current=measure(ROOTS);owned=measure([P,B]);free=os.statvfs(W).f_bavail*os.statvfs(W).f_frsize
    assert free>=5375135956 and current['bytes']+extra+8388608<=67108864 and current['largest'][1]<=8388608
    assert owned['bytes']+extra<=2097152
    return dict(free=free,cumulative=current,successor=owned,device=W.stat().st_dev)
def save(path,value):
    data=value if isinstance(value,bytes) else json.dumps(value,indent=2,sort_keys=True).encode()
    assert len(data)<=1048576
    guard(len(data))
    with path.open('xb') as file:file.write(data);file.flush();os.fsync(file.fileno())

guard(524288)
before=json.loads((P/'preservation-before.json').read_bytes())
changed=[row['path'] for row in before if not Path(row['path']).is_file() or sha(row['path'])!=row['sha256']]
assert not changed, changed
sources=json.loads((R/'pmg-native-fixed-action-correction-2026-12-04/source-manifest.json').read_bytes())
app=[dict(path=row['path'],before=row['afterSHA256'],after=sha(W/row['path'])) for row in sources['files']]
assert len(app)==12 and all(row['before']==row['after'] for row in app)
save(P/'preservation-after.json',dict(priorFiles=len(before),changed=changed,baselineSHA256=sha(P/'preservation-before.json'),appSources=app,base=sources['base'],appDelta='none'))

expected={R/'pmg-native-fixed-action-v8-2026-12-04/next-ipc-proposal.json':'e4b6be491a922d641a47e364bebf9c871f7bff0126f7bd8c044b89c9661af108',
R/'pmg-native-fixed-action-v7-2026-12-04/ipc-offline-recipe.json':'32fd0b23725737744f49cd1c62a3775e1704da38d864f176a0d30ac453451969',
W/'.pmg-review/v6/boundary-control.sb':'8bc611170462b19336728667afd222075b4bcf1bf825b069125f80b576263b33',
R/'pmg-native-fixed-action-v6-2026-12-04/control-finite-write-boundary/receipt.json':'64607e92a6b3ef206f674cef5a75f18a9b490baed3bab0b9a6bc779e6397a51b'}
for path,digest in expected.items():assert sha(path)==digest

oldpins=(B/'INPUT-PINS.json').read_bytes();oldcommand=(B/'RUN-COMMAND.json').read_bytes()
save(P/'inputs-before-final-correction.json',oldpins)
save(P/'command-before-final-correction.json',oldcommand)
final=(B/'stdio-supervisor.py').read_text()
tested=final.replace('import resource\n','')
start=tested.index('def error_fields(');end=tested.index('class Journal:',start)
tested=tested[:start]+tested[end:]
start=tested.index('def child_limits():');end=tested.index('def run(',start)
tested=tested[:start]+tested[end:]
tested=tested.replace(',preexec_fn=child_limits','')
tested=tested.replace("state['supervisorError']=error_fields(error,'S99-supervisor-error',command['argv'])","state['supervisorError']=dict(type=type(error).__name__,errno=getattr(error,'errno',None),message=str(error)[:256])")
assert hashlib.sha256(tested.encode()).hexdigest()==json.loads(oldpins)[str(B/'stdio-supervisor.py')]
(P/'source-tested').mkdir(mode=0o700)
save(P/'source-tested/stdio-supervisor.py',tested.encode())
save(P/'supervisor-correction.patch',''.join(difflib.unified_diff(tested.splitlines(True),final.splitlines(True),fromfile='tested/stdio-supervisor.py',tofile='final/stdio-supervisor.py')).encode())

command=json.loads(oldcommand)
command['supervisorEnvironment']=command['environment']
command['inheritedChildLimits']=dict(RLIMIT_FSIZE=[2097152,2097152],RLIMIT_CORE=[0,0])
# These two unsealed preparation files are finalized here; their prior bytes are retained above.
(B/'RUN-COMMAND.json').write_bytes(json.dumps(command,indent=2,sort_keys=True).encode())
types=Path('/Users/rahuliyer/Library/pnpm/store/v11/links/@types/node/24.19.2/dd786d2cfd24961475d81ea6ee08ece82c69e3cf3076a505048bbce0d6e8e8eb/node_modules/@types/node/child_process.d.ts')
assert sha(types)=='45660ca397a0254c7ed61255fe8174ac0951452e4565207d41313b6fbf5b8431'
paths=[B/name for name in ('stdio-step.cjs','stdio-observer.cjs','stdio-supervisor.py','stdio-policy.sb')]+[Path('/usr/local/bin/node'),Path('/Library/Developer/CommandLineTools/usr/bin/python3'),Path('/usr/bin/sandbox-exec'),types,W/'.pmg-review/v6/boundary-control.sb']
pins={str(path):sha(path) for path in paths}
(B/'INPUT-PINS.json').write_bytes(json.dumps(pins,indent=2,sort_keys=True).encode())
assert not (B/'independent-review.json').exists() and not (B/'state/step-journal.bin').exists()
assert (B/'stdio-policy.sb').read_text()==(W/'.pmg-review/v6/boundary-control.sb').read_text().replace(str(W/'.pmg-review/v6/boundary-state/owned-write.bin'),str(B/'state/step-journal.bin'))

def identity(path):
    real=Path(path).resolve();info=real.stat()
    return dict(path=str(path),realPath=str(real),device=info.st_dev,inode=info.st_ino,bytes=info.st_size,sha256=sha(real))
interpret=json.loads((P/'retained-interpretation.json').read_bytes())
assert interpret['runtime']['sha256']=='5c5950c62eee5fd227a67e4bdfcde81c9add59799bba0949635f3d5ba9661c26'
save(P/'selected-inputs.json',dict(priorPins={str(k):v for k,v in expected.items()},staticInputs=[identity(path) for path in paths],stdlibInterpretationPins={key:interpret[key] for key in ('runtime','tarfile','zlib')},nativeAPI='libproc existing proc_pidinfo flavor3 BsdInfo136; proc_listallpids; code provenance v6 controller; not instantiated in this task',stdlibSourceContracts=dict(tarfile='nts lines164-170; TarInfo.frombuf lines1049-1111',nodeTypes='ChildProcess events540-575, spawn options625-689 and overloads812-892'),version='Node 24.14.1 from retained prior identity; not probed here'))

tests=[]
for source,result,runner in [('test-stdio.cjs','test-stdio-result.json','/usr/local/bin/node'),('test-offline.py','test-offline-result.json','/Library/Developer/CommandLineTools/usr/bin/python3'),('test-prefix-proposal.py','test-prefix-proposal-result.json','/Library/Developer/CommandLineTools/usr/bin/python3'),('test-limits.py','test-limits-result.json','/Library/Developer/CommandLineTools/usr/bin/python3'),('test-journal-initial.py','test-journal-initial-result.json','/Library/Developer/CommandLineTools/usr/bin/python3')]:
    value=json.loads((P/result).read_bytes());assert all(case['passed'] for case in value['cases'])
    tests.append(dict(source=str(B/source),sourceSHA256=sha(B/source),result=str(P/result),resultSHA256=sha(P/result),exit=0,cases=len(value['cases']),argv=[runner]+(['-I','-B'] if runner.endswith('python3') else [])+[str(B/source)],scope=value['scope']))
save(P/'commands-and-tests.json',dict(cwd=str(W),tests=tests,totalCases=sum(t['cases'] for t in tests),nodeEnvironment=dict(HOME=str(B/'test-home'),TMPDIR=str(B/'test-tmp'),PATH='/usr/bin:/bin',LANG='C',ORCA_BACKGROUND_LAUNCH='1'),pythonEnvironment='SDK Python -I -B isolated from PYTHON* and user site; no bytecode writes; ambient shell environment otherwise retained for synthetic runner only',archiveInterpretation=dict(argv=['/Library/Developer/CommandLineTools/usr/bin/python3','-I','-B',str(B/'interpret-retained.py')],exit=0,decompressions=1),testsUsedPriorSupervisor=dict(test='test-offline.py',sourceSHA256=sha(P/'source-tested/stdio-supervisor.py'),laterDelta=str(P/'supervisor-correction.patch')),ordinaryGate='not run: no package command/build or broad gate selected'))
save(P/'source-identities.json',dict(newFiles=[dict(path=str(path),before=None,after=sha(path)) for path in sorted(B.iterdir()) if path.is_file()],originalControllerEdited=False,PMGAppSourceDelta='none',policyBefore=sha(W/'.pmg-review/v6/boundary-control.sb'),policyAfter=sha(B/'stdio-policy.sb'),commandSHA256=sha(B/'RUN-COMMAND.json'),inputPinsSHA256=sha(B/'INPUT-PINS.json')))
delta=''
for path in sorted(B.iterdir()):
    if path.is_file() and path.suffix in ('.py','.cjs','.sb') and path.name!='seal-v10.py':
        delta+=''.join(difflib.unified_diff([],path.read_text().splitlines(True),fromfile='/dev/null',tofile=str(path)))
save(P/'new-source-delta.patch',delta.encode())
resource=guard(131072)
resource.update(reserve=4234285268,margin=1073741824,launchThreshold=5375135956,floor=5308027092,cumulativeCap=67108864,nativeHeadroom=8388608,successorCap=2097152,perFileCap=8388608,remainingSealBound=131072,actualControlExecuted=False,interpretationCount=1,quota='explicit/sampled bounds, not a kernel aggregate quota; no transient peak inferred from final scan')
save(P/'resource-final.json',resource)
for root in (P,B):
    for directory,_,files in os.walk(root):
        for name in files:
            fd=os.open(Path(directory)/name,os.O_RDONLY)
            try:os.fsync(fd)
            finally:os.close(fd)
        fd=os.open(directory,os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
rows=[]
for root in (P,B):
    for directory,_,files in os.walk(root):
        for name in files:
            path=Path(directory)/name
            if path.name!='MANIFEST.json':rows.append(dict(path=str(path),bytes=path.stat().st_size,sha256=sha(path)))
save(P/'MANIFEST.json',dict(files=sorted(rows,key=lambda row:row['path']),scope='v10 report and exact owned preparation tree; v1-v9 preservation in preservation-after.json',selfExcluded=True))
fd=os.open(P,os.O_RDONLY)
try:os.fsync(fd)
finally:os.close(fd)
print(json.dumps(dict(manifest=sha(P/'MANIFEST.json'),files=len(rows),resources=guard(),cases=sum(t['cases'] for t in tests))))
