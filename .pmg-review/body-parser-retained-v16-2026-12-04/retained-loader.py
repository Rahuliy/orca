"""Verified source-only retained-input diagnostic; independent review is mandatory."""
import hashlib,json,os,signal,stat,sys,types
from pathlib import Path
B=Path(__file__).resolve().parent
P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v16-2026-12-04')
SDK='/Library/Developer/CommandLineTools/usr/bin/python3'
NAMES={'closed-prefix.py','strict-policy.py','composition.py','declaration-observation.py','preparation-budget.py'}
def read(path,cap):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        before=os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size>cap:raise ValueError('input type/size')
        chunks=[];count=0
        while True:
            value=os.read(fd,min(4096,cap+1-count))
            if not value:break
            count+=len(value)
            if count>cap:raise ValueError('bounded input read')
            chunks.append(value)
        after=os.fstat(fd);named=Path(path).lstat();key=lambda x:(x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns)
        if not stat.S_ISREG(named.st_mode) or key(before)!=key(after) or key(before)!=key(named) or count!=before.st_size:raise ValueError('input changed')
        return b''.join(chunks)
    finally:os.close(fd)
def digest(data):return hashlib.sha256(data).hexdigest()
def load(pins=None,reader=read):
    pins=json.loads(reader(B/'SOURCE-PINS.json',8192)) if pins is None else pins
    if set(pins)!=NAMES:raise ValueError('complete exact helper graph required')
    snapshots={name:reader(B/name,65536) for name in pins}
    for name,data in snapshots.items():
        if digest(data)!=pins[name]:raise ValueError('helper snapshot identity mismatch')
    def module(name,bindings={}):
        result=types.ModuleType(name.replace('-','_'));result.__file__=str(B/name);result.__dict__.update(bindings)
        exec(compile(snapshots[name],result.__file__,'exec'),result.__dict__);return result
    budget=module('preparation-budget.py');prefix=module('closed-prefix.py');observer=module('declaration-observation.py')
    policy=module('strict-policy.py',dict(PREFIX=prefix,OBSERVER=observer))
    composition_id=digest(json.dumps(pins,sort_keys=True,separators=(',',':')).encode())
    composition=module('composition.py',dict(POLICY=policy,BUDGET=budget,COMPOSITION_ID=composition_id))
    return composition
def verified_configuration(reader=read):
    command_bytes=reader(B/'RUN-COMMAND.json',8192);command=json.loads(command_bytes)
    review_bytes=reader(B/'independent-review.json',8192);review=json.loads(review_bytes)
    pins=json.loads(reader(B/'SOURCE-PINS.json',8192));runtime=json.loads(reader(B/'RUNTIME-PINS.json',8192))
    if (review.get('decision')!='approved-one-retained-body-parser-diagnostic'
        or not isinstance(review.get('reviewer'),str) or not review.get('reviewer') or review['reviewer']=='orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24'
        or not review.get('evidence') or review.get('run_command_sha256')!=digest(command_bytes)
        or review.get('loader_sha256')!=digest(reader(B/'retained-loader.py',65536))
        or review.get('source_sha256')!=pins
        or review.get('runtime_pins_sha256')!=digest(reader(B/'RUNTIME-PINS.json',8192))
        or review.get('diagnostic_invocation_id')!=command.get('invocation_id')):
        raise ValueError('independent exact-source diagnostic review missing or mismatched')
    if command['argv']!=[SDK,'-I','-B',str(B/'retained-loader.py')] or command['cwd']!=str(B) or command['environment']!={'PATH':'/usr/bin:/bin','LANG':'C'}:
        raise ValueError('literal diagnostic invocation required')
    if command['output']!=str(P/'actual-retained-diagnostic') or command['deadline_seconds']!=15 or command['input']['path']!='/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action/.pmg-review/body-parser-archive-v15-2026-12-04/actual-inspection/verified-input.tgz':
        raise ValueError('literal retained input/output required')
    if set(runtime)!={'python','tarfile','zlib'} or runtime['python']['path']!=SDK or runtime['python']['sha256']!='5c5950c62eee5fd227a67e4bdfcde81c9add59799bba0949635f3d5ba9661c26' or runtime['tarfile']['sha256']!='650f45bb9286754f3cc1ecfc52efd569e5b3d6a61035be5ac06709a49954635f':raise ValueError('complete selected SDK/stdlib runtime required')
    for pin in runtime.values():
        path=Path(pin['path']).resolve(strict=True)
        if str(path)!=pin['realPath']:raise ValueError('runtime physical path changed')
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            before=os.fstat(fd);hasher=hashlib.sha256();count=0
            if not stat.S_ISREG(before.st_mode) or (before.st_dev,before.st_ino,before.st_size)!=(pin['device'],pin['inode'],pin['bytes']):raise ValueError('runtime identity changed')
            while True:
                data=os.read(fd,65536)
                if not data:break
                count+=len(data);hasher.update(data)
                if count>before.st_size:raise ValueError('runtime grew')
            if count!=before.st_size or os.fstat(fd).st_mtime_ns!=before.st_mtime_ns or hasher.hexdigest()!=pin['sha256']:raise ValueError('runtime bytes changed')
        finally:os.close(fd)
    return command,pins,digest(review_bytes)
def sync_output_ancestry():
    anchor=P.parent;parent=os.open(anchor,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        child=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            opened=os.fstat(child);named=P.lstat()
            if not stat.S_ISDIR(named.st_mode) or opened.st_uid!=os.getuid() or stat.S_IMODE(opened.st_mode)!=0o700 or (opened.st_dev,opened.st_ino)!=(named.st_dev,named.st_ino) or opened.st_dev!=os.fstat(parent).st_dev:raise ValueError('owned private output ancestry required')
            os.fsync(child);os.fsync(parent)
        finally:os.close(child)
    finally:os.close(parent)
def bounded_stdout(result):
    payload=json.dumps(result)
    if len(payload.encode())>32768:return json.dumps(dict(state='unknown',reason='bounded caller output refused; durable files retained',relaunch_allowed=False,operational_admission=False)),False
    return payload,True
def main():
    if sys.argv[1:]:raise ValueError('no diagnostic parameters supported')
    command,pins,review_sha=verified_configuration()
    m=load(pins);m.budget(65536);sync_output_ancestry()
    if os.path.lexists(command['output']):raise ValueError('consumed or unknown diagnostic; receipt-only HOLD, no relaunch')
    source=m.FileInput(command['input']['path'],{key:value for key,value in command['input'].items() if key!='path'})
    store=m.Store(command['output'])
    def expired(sig,frame):raise TimeoutError('15-second retained diagnostic deadline')
    signal.signal(signal.SIGALRM,expired);signal.setitimer(signal.ITIMER_REAL,15)
    try:result=m.inspect(source,store)
    finally:signal.setitimer(signal.ITIMER_REAL,0)
    result['review_sha256']=review_sha;result['diagnostic_invocation_id']=command['invocation_id']
    payload,complete=bounded_stdout(result);print(payload)
    return 0 if complete and m.success(result) else 1
if __name__=='__main__':raise SystemExit(main())
