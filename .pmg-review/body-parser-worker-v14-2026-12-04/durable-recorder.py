"""Receipt-only caller for the exact reviewed supervisor; never signals a process."""
import hashlib
import json
import os
from pathlib import Path
import selectors
import stat
import subprocess
import time
import uuid

B=Path(__file__).resolve().parent
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action')
R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews')
P=R/'pmg-native-fixed-action-v14-2026-12-04'
SELECTED=W/'.pmg-review/v10-offline-preparation-2026-12-04'
COMMAND_SHA='176665b8cde44e336cb962d5840709a6e09674deb64cc75853cfd5550fd0e80e'
INPUT_SHA='0c966661321dfc0de665188f02436c89ec81a973b3cf12e652af453a09a920e1'
CAP=65536
SLOT=16384
DEADLINE=15

def sha(data):return hashlib.sha256(data).hexdigest()
def encode(value):return json.dumps(value,sort_keys=True,separators=(',',':')).encode()
def error_fields(error,phase):
    return dict(phase=phase,name=type(error).__name__,errno=getattr(error,'errno',None),
                syscall=getattr(error,'syscall',None),path=str(getattr(error,'filename',''))[:256] or None,
                message=str(error)[:256])
def regular_read(path,cap):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        before=os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size>cap:raise ValueError('selected regular input bound')
        parts=[];size=0
        while True:
            value=os.read(fd,min(4096,cap+1-size))
            if not value:break
            size+=len(value)
            if size>cap:raise ValueError('selected read ceiling')
            parts.append(value)
        after=os.fstat(fd);current=Path(path).lstat()
        key=lambda info:(info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns)
        if not stat.S_ISREG(current.st_mode) or key(before)!=key(after) or key(before)!=key(current):raise ValueError('selected input changed')
        return b''.join(parts)
    finally:os.close(fd)

def static_hash(path,expected):
    real=Path(path).resolve(strict=True)
    if str(real)!=expected['realPath']:raise ValueError('selected physical input changed')
    fd=os.open(real,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        before=os.fstat(fd)
        key=lambda info:(info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns)
        if not stat.S_ISREG(before.st_mode) or (before.st_dev,before.st_ino,before.st_size)!=(expected['device'],expected['inode'],expected['bytes']):raise ValueError('selected input identity changed')
        if before.st_size>268435456:raise ValueError('selected static input bound')
        digest=hashlib.sha256();count=0
        while True:
            part=os.read(fd,65536)
            if not part:break
            count+=len(part)
            if count>before.st_size:raise ValueError('selected input grew')
            digest.update(part)
        if count!=before.st_size or key(before)!=key(os.fstat(fd)) or key(before)!=key(real.lstat()):raise ValueError('selected input changed during hash')
        return digest.hexdigest()
    finally:os.close(fd)

def resource_guard(extra=0):
    roots=[R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,15)]+[W/'.pmg-review']
    def values(selected):
        return [info.st_size for root in selected for directory,_,files in os.walk(root,followlinks=False)
                for file in files for info in [(Path(directory)/file).lstat()] if stat.S_ISREG(info.st_mode)]
    sizes=values(roots);own=values([P,B]);review=sum((R/name).stat().st_size for name in ('pmg-v10-stdio-independent-review-2026-12-04.md','pmg-v12-root-review-2026-12-04.md','pmg-v13-root-review-2026-12-04.md'))
    free=min(os.statvfs(root).f_bavail*os.statvfs(root).f_frsize for root in (W,P))
    cumulative=sum(sizes)+review
    new_total=max(sum(own),cumulative-40620685)
    if free<5375135956 or cumulative+extra+8388608>67108864 or new_total+extra>2097152 or max(sizes,default=0)>8388608:
        raise RuntimeError('protected capacity HOLD; no relaunch')
    return dict(free=free,cumulative=cumulative,successor=sum(own),newSinceEntry=new_total,prospective=extra)

class Recorder:
    def __init__(self,path,intent):
        self.path=Path(path);self.intent=intent;self.failed=False;self.errors=[];self.fds={};self.ids={};self.offsets={'stdout':0,'stderr':0};self.generation=0
        resource_guard(176128)
        if 'PUBLICATION' not in globals():raise ValueError('verified publication snapshot required')
        self.publication=PUBLICATION.publish(self.path,intent)
        try:
            self.save('intent.json',dict(**intent,state='unknown',relaunchAllowed=False))
            for name,size in [('stdout.bin',CAP),('stderr.bin',CAP),('status.bin',2*SLOT)]:
                fd=os.open(self.path/name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
                self.fds[name]=fd;self.ids[name]=os.fstat(fd)
                self.write_all(fd,b'\0'*size,0);os.fsync(fd)
            self.slot(0,dict(intent=intent,state='unknown',relaunchAllowed=False))
            self.sync_directory()
        except BaseException:
            self.close();raise
    def sync_directory(self):
        fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW)
        try:os.fsync(fd)
        finally:os.close(fd)
    def write_all(self,fd,data,offset):
        done=0
        while done<len(data):
            count=os.pwrite(fd,data[done:],offset+done)
            if count<=0:raise OSError('zero caller write')
            done+=count
    def verify_directory(self):
        directory=self.path.lstat()
        if not stat.S_ISDIR(directory.st_mode) or (directory.st_dev,directory.st_ino)!=tuple(self.publication['childIdentity']) or directory.st_uid!=os.getuid() or stat.S_IMODE(directory.st_mode)!=0o700:
            raise ValueError('published private directory identity changed')
    def verify(self,name,size):
        self.verify_directory()
        current=(self.path/name).lstat();initial=self.ids[name]
        if not stat.S_ISREG(current.st_mode) or (current.st_dev,current.st_ino,current.st_size)!=(initial.st_dev,initial.st_ino,size):
            raise ValueError('caller output identity changed')
    def slot(self,index,value):
        payload=encode(value);envelope=encode(dict(sha256=sha(payload),payload=payload.decode()))
        if len(envelope)+1>SLOT:raise ValueError('caller status ceiling')
        data=envelope+b'\n'+b'\0'*(SLOT-len(envelope)-1);fd=self.fds['status.bin']
        self.write_all(fd,data,index*SLOT);os.fsync(fd);self.verify('status.bin',2*SLOT)
        if os.pread(fd,SLOT,index*SLOT)!=data:raise ValueError('caller status readback mismatch')
    def fail(self,error,phase):
        self.failed=True
        if len(self.errors)<8:self.errors.append(error_fields(error,phase))
    def update(self,value):
        if self.failed:return False
        try:
            self.generation+=1;self.slot(1,dict(intent=self.intent,generation=self.generation,observation=value,relaunchAllowed=False));return True
        except BaseException as error:self.fail(error,'status');return False
    def capture(self,name,value):
        if self.failed:return False
        try:
            offset=self.offsets[name]
            if offset+len(value)>CAP:raise ValueError('caller stream ceiling')
            fd=self.fds[name+'.bin'];self.write_all(fd,value,offset);os.fsync(fd);self.verify(name+'.bin',CAP)
            if os.pread(fd,len(value),offset)!=value:raise ValueError('caller stream readback mismatch')
            self.offsets[name]+=len(value);return True
        except BaseException as error:self.fail(error,'capture-'+name);return False
    def save(self,name,value):
        self.verify_directory()
        if name not in ('intent.json','terminal.json'):raise ValueError('unselected caller receipt')
        data=encode(value)
        if len(data)>4096:raise ValueError('caller receipt cap')
        resource_guard(len(data))
        fd=os.open(self.path/name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        try:
            identity=os.fstat(fd);self.write_all(fd,data,0);os.fsync(fd)
            current=(self.path/name).lstat()
            if not stat.S_ISREG(current.st_mode) or (current.st_dev,current.st_ino)!=(identity.st_dev,identity.st_ino):raise ValueError('caller receipt replaced')
            if os.pread(fd,len(data)+1,0)!=data:raise ValueError('caller receipt readback mismatch')
            self.sync_directory()
        finally:os.close(fd)
    def close(self):
        for fd in self.fds.values():
            try:os.close(fd)
            except OSError:pass
        self.fds={}

class Pipes:
    def __init__(self,process):
        self.selector=selectors.DefaultSelector()
        try:
            for name,pipe in [('stdout',process.stdout),('stderr',process.stderr)]:
                os.set_blocking(pipe.fileno(),False);self.selector.register(pipe,selectors.EVENT_READ,name)
        except BaseException:self.close();raise
    def read(self,timeout):
        events=[]
        for key,_ in self.selector.select(timeout):
            value=os.read(key.fd,8192)
            if not value:self.selector.unregister(key.fileobj);key.fileobj.close()
            events.append((key.data,value or None))
        return events
    def closed(self):return not bool(self.selector.get_map())
    def close(self):
        try:
            for key in list(self.selector.get_map().values()):key.fileobj.close()
        finally:self.selector.close()

def capture(command,recorder,launch=subprocess.Popen,pipes=Pipes,now=time.monotonic,guard=resource_guard):
    started=now();process=None;channel=None;streams={'stdout':bytearray(),'stderr':bytearray()}
    result=dict(state='unknown',exitAuthoritative=False,directParentReaped=False,captureComplete=False,
                observedExit=None,parentPid=None,launcherPid=os.getpid(),uid=os.getuid(),seenBytes=0,retainedBytes=0,errors=[],signalsSent=0,relaunchAllowed=False)
    phase='prelaunch'
    def error(exc,where):
        if len(result['errors'])<8:result['errors'].append(error_fields(exc,where))
    def snapshot():
        return dict(**result,stdoutBytes=len(streams['stdout']),stderrBytes=len(streams['stderr']),
                    stdoutSHA256=sha(streams['stdout']),stderrSHA256=sha(streams['stderr']))
    try:
        guard(32768)
        if not recorder.update(dict(step='C10-before-Popen',argv=command['supervisorArgv'])):raise RuntimeError('prelaunch persistence unknown')
        phase='Popen'
        process=launch(command['supervisorArgv'],cwd=command['cwd'],env=command['supervisorEnvironment'],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        result['parentPid']=process.pid
        recorder.update(dict(step='C20-direct-Popen-handle',pid=process.pid,launcherPid=os.getpid(),uid=os.getuid(),
                             ownership='created direct Popen handle; never signals PID/group'))
        phase='capture';channel=pipes(process)
        while now()-started<DEADLINE:
            guard()
            for name,value in channel.read(min(0.05,max(0,DEADLINE-(now()-started)))):
                if value is not None:
                    result['seenBytes']+=len(value)
                    keep=value[:max(0,CAP-result['retainedBytes'])]
                    streams[name].extend(keep);result['retainedBytes']+=len(keep)
                    recorder.capture(name,keep)
                    if result['seenBytes']>CAP:raise ValueError('caller observed stream cutoff; effect unknown')
            result['observedExit']=process.poll()
            recorder.update(snapshot())
            if result['observedExit'] is not None and channel.closed():
                result['captureComplete']=True;break
        if not result['captureComplete']:raise TimeoutError('caller deadline or open streams; effect unknown')
    except BaseException as exc:error(exc,phase)
    finally:
        if process is not None:
            try:
                observed=process.poll()
                if observed is not None:
                    result['observedExit']=observed
                    result['observedExit']=process.wait(timeout=0)
                    result['exitAuthoritative']=True;result['directParentReaped']=True
            except BaseException as exc:error(exc,'direct-reap')
        if channel is not None:
            try:channel.close()
            except BaseException as exc:error(exc,'capture-close')
        elif process is not None:
            for name in ('stdout','stderr'):
                pipe=getattr(process,name,None)
                if pipe is not None:
                    try:pipe.close()
                    except BaseException as exc:error(exc,'unregistered-pipe-close')
        result['elapsedSeconds']=round(now()-started,6)
        result.update(stdoutBytes=len(streams['stdout']),stderrBytes=len(streams['stderr']),stdoutSHA256=sha(streams['stdout']),stderrSHA256=sha(streams['stderr']))
        result['recorderFailed']=recorder.failed
        result['recorderErrors']=list(recorder.errors)
        result['state']='captured-direct-exit' if result['exitAuthoritative'] and result['directParentReaped'] and result['captureComplete'] and not result['errors'] and not recorder.failed else 'unknown'
        if not recorder.update(result):
            result['state']='unknown';result['recorderFailed']=recorder.failed;result['recorderErrors']=list(recorder.errors)
    return result,streams

def preflight():
    command_bytes=regular_read(SELECTED/'RUN-COMMAND.json',16384)
    pins_bytes=regular_read(SELECTED/'INPUT-PINS.json',16384)
    if sha(command_bytes)!=COMMAND_SHA or sha(pins_bytes)!=INPUT_SHA:raise ValueError('selected command/input map mismatch')
    command=json.loads(command_bytes);pins=json.loads(pins_bytes)
    caller=json.loads(regular_read(B/'CALLER-COMMAND.json',16384))
    if caller['callerSHA256']!=sha(Path(__file__).read_bytes()) or set(caller['inputs'])!=set(pins):raise ValueError('caller source/input map mismatch')
    if (caller['argv'],caller['cwd'],caller['environment'])!=(command['supervisorArgv'],command['cwd'],command['supervisorEnvironment']):raise ValueError('caller command mismatch')
    for path,digest in pins.items():
        expected=caller['inputs'][path]
        if expected['sha256']!=digest or static_hash(path,expected)!=digest:raise ValueError('selected static input mismatch')
    review_bytes=regular_read(SELECTED/'independent-review.json',8192);review=json.loads(review_bytes)
    if review.get('approved') is not True or review.get('commandSHA256')!=COMMAND_SHA or review.get('inputs')!=pins:
        raise ValueError('exact independent review missing/mismatched')
    if not review.get('reviewer') or review['reviewer']=='orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24':raise ValueError('independent reviewer required')
    if os.path.lexists(SELECTED/'state/step-journal.bin') or os.path.lexists(P/'stdio-actual'):raise ValueError('consumed/unknown attempt; no relaunch')
    resource_guard(212992)
    return command,pins,sha(review_bytes)

def main():
    # No invocation until root has reviewed this exact adapter and released it.
    command,pins,review_sha=preflight()
    intent=dict(invocationId=str(uuid.uuid4()),argv=command['supervisorArgv'],cwd=command['cwd'],environment=command['supervisorEnvironment'],
        commandSHA256=COMMAND_SHA,inputPinsSHA256=INPUT_SHA,approvalSHA256=review_sha,callerSHA256=sha(Path(__file__).read_bytes()),
        deadlineSeconds=DEADLINE,retainedStreamsCap=CAP,scope='receipt-only; no caller signals, controls or descendant containment')
    recorder=Recorder(P/'stdio-actual',intent)
    try:
        result,_=capture(command,recorder)
        try:recorder.save('terminal.json',dict(invocationId=intent['invocationId'],**result))
        except BaseException as exc:
            result['state']='unknown';result['terminalPersistenceError']=error_fields(exc,'terminal-save')
        print(json.dumps(result))
        return 0 if result['state']=='captured-direct-exit' else 1
    finally:recorder.close()

class SourceOnlyAttempt:
    def __init__(self,path,intent):
        if not isinstance(intent.get('invocationId'),str) or not intent['invocationId']:raise ValueError('original invocation identity required')
        self.path=Path(path);self.intent=dict(intent);self.consumed=False

    def run(self,command,*,executor,channels,clock):
        if self.consumed:return dict(state='unknown',relaunchAllowed=False,reason='original attempt already consumed')
        self.consumed=True
        recorder=None
        try:
            recorder=Recorder(self.path,self.intent)
            result,_=capture(command,recorder,launch=executor,pipes=channels,now=clock)
            try:recorder.save('terminal.json',dict(invocationId=self.intent['invocationId'],**result))
            except BaseException as error:
                result['state']='unknown';result['terminalPersistenceError']=error_fields(error,'terminal-save')
            return result
        except BaseException as error:
            return dict(state='unknown',relaunchAllowed=False,error=error_fields(error,'publication-or-receipt'))
        finally:
            if recorder is not None:recorder.close()

    @staticmethod
    def recover(path,original_identity=None):
        return dict(state='unknown',relaunchAllowed=False,reason='no runtime-confirmed original outcome; file visibility never rearms',originalIdentity=original_identity)

if __name__=='__main__':raise SystemExit('inactive source-only successor; no actual invocation selected')
