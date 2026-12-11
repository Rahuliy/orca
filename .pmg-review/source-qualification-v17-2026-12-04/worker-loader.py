import hashlib,json,os,stat,types
from pathlib import Path
B=Path(__file__).resolve().parent
def read(path,cap):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        before=os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size>cap:raise ValueError('input type/size')
        data=b''
        while True:
            part=os.read(fd,min(65536,cap+1-len(data)))
            if not part:break
            data+=part
            if len(data)>cap:raise ValueError('input cap')
        after=os.fstat(fd);current=Path(path).lstat()
        key=lambda x:(x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns)
        if not stat.S_ISREG(current.st_mode) or key(before)!=key(after) or key(before)!=key(current) or len(data)!=before.st_size:raise ValueError('input identity changed')
        return data
    finally:os.close(fd)
def load(expected_config_sha256,reader=read):
    raw=reader(B/'WORKER-CONFIG.json',32768)
    if hashlib.sha256(raw).hexdigest()!=expected_config_sha256:raise ValueError('reviewed config changed')
    config=json.loads(raw)
    if config['id']!='pmg-file-worker-v17' or config['childPath']!=str(B/'worker-child.cjs') or config['argv']!=['/usr/bin/sandbox-exec','-f',config['profile'],'/usr/local/bin/node',str(B/'worker-entry.cjs')]:raise ValueError('literal command changed')
    if config['cwd']!='/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action':raise ValueError('literal cwd changed')
    expected_names={'worker-budget.py','directory-publication.py','durable-recorder.py','worker-controller.py','worker-caller.py','worker-core.cjs','worker-child.cjs','worker-entry.cjs','worker-loader.py','outer-capture.py'}
    expected_paths={str(B/n) for n in expected_names}|{config['profile']}
    if set(config['sourcePins'])!=expected_paths:raise ValueError('complete exact graph required')
    if config['profile']!='/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action/.pmg-review/closed-parser-publication-v13-2026-12-04/inactive-worker-policy.sb':raise ValueError('unchanged policy path required')
    if config['prospectiveCallerOutput']!='/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v17-2026-12-04/future-worker-inner' or config['outerOutput']!='/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v17-2026-12-04/future-worker-outer':raise ValueError('literal receipt anchors required')
    snapshots={}
    for path,want in config['sourcePins'].items():
        data=reader(Path(path),65536)
        if hashlib.sha256(data).hexdigest()!=want:raise ValueError('whole input graph changed')
        snapshots[path]=data
    for pin in config['physicalInputs']:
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
            if count!=before.st_size or os.fstat(fd).st_mtime_ns!=before.st_mtime_ns or hasher.hexdigest()!=pin['sha256']:raise ValueError('runtime content changed')
        finally:os.close(fd)
    def module(path,bindings={}):
        namespace=types.ModuleType(Path(path).stem);namespace.__file__=str(path);namespace.__dict__.update(bindings)
        exec(compile(snapshots[str(path)],str(path),'exec'),namespace.__dict__);return namespace
    stage=module(B/'worker-budget.py')
    stage.verify_history()
    publication=module(B/'directory-publication.py')
    recorder=module(B/'durable-recorder.py',dict(PUBLICATION=publication,STAGE=stage))
    controller=module(B/'worker-controller.py')
    caller=module(B/'worker-caller.py',dict(RECORDER=recorder,CONTROLLER=controller,CONFIG=config,CONFIG_SHA256=expected_config_sha256))
    outer=module(B/'outer-capture.py',dict(RECORDER=recorder,CONFIG=config,CONFIG_SHA256=expected_config_sha256))
    return dict(config=config,recorder=recorder,controller=controller,caller=caller,outer=outer,stage=stage,publication=publication)
def release(reader=read):
    gate=json.loads(reader(B/'worker-execution-selection.json',8192))
    if (gate.get('reviewApproved') is not True or gate.get('executionSelected') is not True
        or not isinstance(gate.get('reviewer'),str) or not gate['reviewer']
        or gate['reviewer']=='orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24'
        or not gate.get('selectionRef') or gate['selectionRef']=='msg_ebe1cf8ddf5b'
        or not gate.get('invocationId') or not isinstance(gate.get('configSHA256'),str)):
        raise ValueError('separate independent review and execution selection required')
    return gate
def prepare_runtime(config):
    # Future gated preparation only; each entry is synced before any child effect.
    for key in ('HOME','TMPDIR'):
        path=Path(config['environment'][key])
        if path.parent!=B or path.name not in ('future-worker-home','future-worker-tmp'):raise ValueError('literal private runtime path')
        parent=os.open(B,os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY)
        try:
            if os.path.lexists(path):raise ValueError('prior runtime preparation unknown; no relaunch')
            os.mkdir(path.name,0o700,dir_fd=parent)
            child=os.open(path.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY,dir_fd=parent)
            try:
                info=os.fstat(child)
                if info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)!=0o700:raise ValueError('private owned runtime')
                os.fsync(child);os.fsync(parent)
            finally:os.close(child)
        finally:os.close(parent)

def run_selected(mode,*,gate=None,modules=None):
    import time
    gate=release() if gate is None else gate
    modules=load(gate['configSHA256']) if modules is None else modules
    config=modules['config'];identity=gate['invocationId']
    if mode=='--outer':
        for name in ('outerOutput','prospectiveCallerOutput'):
            target=Path(config[name])
            if os.path.lexists(target) or os.path.lexists(str(target)+'.intent.json'):raise ValueError('consumed/unknown output; no relaunch')
        modules['stage'].guard(config['futureAllocation'])
        prepare_runtime(config)
        return modules['outer'].OuterAttempt(config['outerOutput'],identity).run(launch=modules['recorder'].subprocess.Popen,pipes=modules['recorder'].Pipes,clock=time.monotonic)
    if mode=='--inner':
        # Original outer claim must already identify this exact selected invocation.
        claim=json.loads(read(Path(config['outerOutput']+'.intent.json'),4096))
        if claim['intent']['invocationId']!=identity or claim['intent']['configurationSHA256']!=gate['configSHA256']:raise ValueError('original outer claim mismatch')
        return modules['caller'].WorkerAttempt(config['prospectiveCallerOutput'],identity).run(spawn=modules['caller'].native_spawn,pipes=modules['caller'].native_pipes,clock=time.monotonic)
    raise ValueError('literal outer/inner mode')

def main():
    import sys
    if len(sys.argv)!=2 or sys.argv[1] not in ('--outer','--inner'):raise ValueError('literal caller mode required')
    gate=release();modules=load(gate['configSHA256']);config=modules['config']
    expected=config['callerArgv'] if sys.argv[1]=='--outer' else config['innerArgv']
    if expected!=['/Library/Developer/CommandLineTools/usr/bin/python3','-I','-B',str(B/'worker-loader.py'),sys.argv[1]]:raise ValueError('literal authoritative caller')
    if dict(os.environ)!=config['callerEnvironment'] or os.getcwd()!=config['cwd']:raise ValueError('literal caller environment/cwd')
    result=run_selected(sys.argv[1],gate=gate,modules=modules);data=json.dumps(result)
    if len(data.encode())>16384:raise ValueError('terminal caller output cap')
    print(data)
    return 0 if result.get('state') in ('original-caller-and-worker-observed','synthetic-worker-observed') else 1
if __name__=='__main__':
    try:raise SystemExit(main())
    except (OSError,ValueError,KeyError,TypeError):raise SystemExit('inactive or mismatched independent execution selection; no launch')
