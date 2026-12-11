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
    if config['id']!='pmg-file-worker-v15' or config['childPath']!=str(B/'worker-child.cjs') or config['argv']!=['/usr/bin/sandbox-exec','-f',config['profile'],'/usr/local/bin/node',str(B/'worker-entry.cjs')]:raise ValueError('literal command changed')
    if config['cwd']!='/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action':raise ValueError('literal cwd changed')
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
    stage=module(B.parent/'body-parser-archive-v15-2026-12-04/stage-budget.py')
    publication=module(B/'directory-publication.py')
    recorder=module(B/'durable-recorder.py',dict(PUBLICATION=publication,STAGE=stage))
    controller=module(B/'worker-controller.py')
    caller=module(B/'worker-caller.py',dict(RECORDER=recorder,CONTROLLER=controller,CONFIG=config,CONFIG_SHA256=expected_config_sha256))
    return dict(config=config,recorder=recorder,controller=controller,caller=caller)
def release(reader=read):
    gate=json.loads(reader(B/'worker-execution-selection.json',8192))
    if (gate.get('reviewApproved') is not True or gate.get('executionSelected') is not True
        or not isinstance(gate.get('reviewer'),str) or not gate['reviewer']
        or gate['reviewer']=='orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24'
        or not gate.get('selectionRef') or gate['selectionRef']=='msg_c0f9a2d795e6'
        or not gate.get('invocationId') or not isinstance(gate.get('configSHA256'),str)):
        raise ValueError('separate independent review and execution selection required')
    return gate
def main():
    import time
    gate=release();modules=load(gate['configSHA256']);config=modules['config']
    if config['callerArgv']!=['/Library/Developer/CommandLineTools/usr/bin/python3','-I','-B',str(B/'worker-loader.py')]:raise ValueError('literal caller required')
    target=Path(config['prospectiveCallerOutput'])
    if os.path.lexists(target) or os.path.lexists(target.parent/(target.name+'.intent.json')):raise ValueError('original unknown/consumed attempt; no relaunch')
    for key in ('HOME','TMPDIR'):
        directory=Path(config['environment'][key]);info=directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)!=0o700:raise ValueError('future private runtime paths not qualified')
    modules['recorder'].resource_guard(212992)
    result=modules['caller'].WorkerAttempt(target,gate['invocationId']).run(spawn=modules['caller'].native_spawn,pipes=modules['caller'].native_pipes,clock=time.monotonic)
    print(json.dumps(result));return 0 if result['state']=='synthetic-worker-observed' else 1
if __name__=='__main__':
    try:raise SystemExit(main())
    except (OSError,ValueError,KeyError,TypeError):raise SystemExit('inactive or mismatched Worker review/execution/input gate; no launch')
