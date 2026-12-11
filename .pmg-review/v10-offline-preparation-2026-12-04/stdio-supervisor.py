import base64
import ctypes
import hashlib
import json
import os
from pathlib import Path
import selectors
import resource
import signal
import stat
import subprocess
import time
import uuid

SLOT = 16384

def digest(data):
    return hashlib.sha256(data).hexdigest()

def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()

def error_fields(error, step, argv=None):
    def value(name):
        item=getattr(error,name,None)
        return str(item)[:256] if isinstance(item,(str,int)) else None
    return dict(step=step,name=type(error).__name__,message=str(error)[:256],
                code=value('code'),errno=getattr(error,'errno',None),syscall=value('syscall'),
                path=value('filename'),filename2=value('filename2'),argv=argv,
                ownProperties=[str(key)[:256] for key in list(vars(error))[:16]])

class Journal:
    def __init__(self, path, intent):
        self.path = Path(path)
        self.fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        self.identity = os.fstat(self.fd)
        self.intent = intent
        self.generation = 0
        self.failed = False
        self.last_error = None
        try:
            self._write(b'\0' * (2*SLOT), 0)
            self._slot(0, dict(intent=intent, state='unknown', relaunchAllowed=False))
            os.fsync(self.fd)
            directory = os.open(self.path.parent, os.O_RDONLY)
            try: os.fsync(directory)
            finally: os.close(directory)
        except BaseException:
            os.close(self.fd)
            raise

    def _write(self, data, offset):
        done = 0
        while done < len(data):
            count = os.pwrite(self.fd, data[done:], offset+done)
            if count <= 0: raise OSError('short journal write')
            done += count

    def _slot(self, index, value):
        payload = encoded(value)
        envelope = encoded(dict(sha256=digest(payload), payload=base64.b64encode(payload).decode()))
        if len(envelope)+1 > SLOT: raise ValueError('journal slot bound')
        self._write(envelope+b'\n'+b'\0'*(SLOT-len(envelope)-1), index*SLOT)
        os.fsync(self.fd)
        current = os.stat(self.path, follow_symlinks=False)
        if not stat.S_ISREG(current.st_mode) or (current.st_dev,current.st_ino,current.st_size) != (self.identity.st_dev,self.identity.st_ino,2*SLOT):
            raise OSError('journal identity changed')
        actual = os.pread(self.fd,SLOT,index*SLOT).split(b'\n',1)[0]
        if actual != envelope: raise OSError('journal readback mismatch')

    def update(self, value):
        if self.failed: return False
        try:
            self.generation += 1
            self._slot(1, dict(intent=self.intent,generation=self.generation,relaunchAllowed=False,**value))
            return True
        except BaseException as error:
            self.failed = True
            self.last_error = dict(type=type(error).__name__,errno=getattr(error,'errno',None),message=str(error)[:256])
            return False

    def close(self):
        os.close(self.fd)

def incarnation(value):
    return tuple(value[k] for k in ('pid','uid','start_seconds','start_microseconds'))

def owned(saved, current, parents, root, supervisor_pid, uid):
    if not saved or not current or incarnation(saved) != incarnation(current) or current['uid'] != uid: return False
    pid = current['pid']
    visited = set()
    while pid not in visited and len(visited) < 64:
        visited.add(pid)
        if pid == root['pid']:
            return parents.get(pid) == supervisor_pid
        pid = parents.get(pid)
        if pid is None: return False
    return False

def retire(saved, root, api, uid, supervisor_pid, sig, record):
    try:
        current = api.identity(saved['pid'])
        parents = api.parents()
        current_root = api.identity(root['pid'])
        if not current_root or incarnation(current_root) != incarnation(root) or not owned(saved,current,parents,root,supervisor_pid,uid):
            return dict(status='withheld-ownership-unknown',signal=sig,identity=saved)
        action = dict(status='signal-intent',signal=sig,identity=saved)
        if not record(action): return dict(status='withheld-evidence-failure',signal=sig,identity=saved)
        api.send(saved['pid'],sig)
        return dict(status='signal-returned',signal=sig,identity=saved)
    except BaseException as error:
        return dict(status='signal-unknown-or-denied',signal=sig,identity=saved,error=type(error).__name__,errno=getattr(error,'errno',None))

class Native:
    def __init__(self):
        class BsdInfo(ctypes.Structure):
            _fields_ = [(name,ctypes.c_uint32) for name in ('flags','status','xstatus','pid','ppid','uid','gid','ruid','rgid','svuid','svgid','reserved')] + [('comm',ctypes.c_char*16),('name',ctypes.c_char*32)] + [(name,ctypes.c_uint32) for name in ('nfiles','pgid','pjobc','tdev','tpgid')] + [('nice',ctypes.c_int32),('start_seconds',ctypes.c_uint64),('start_microseconds',ctypes.c_uint64)]
        assert ctypes.sizeof(BsdInfo)==136
        self.Info=BsdInfo
        self.lib=ctypes.CDLL('/usr/lib/libproc.dylib',use_errno=True)
        self.lib.proc_pidinfo.argtypes=[ctypes.c_int,ctypes.c_int,ctypes.c_uint64,ctypes.c_void_p,ctypes.c_int]
        self.lib.proc_pidinfo.restype=ctypes.c_int
        self.lib.proc_listallpids.argtypes=[ctypes.c_void_p,ctypes.c_int]
        self.lib.proc_listallpids.restype=ctypes.c_int

    def identity(self,pid):
        value=self.Info()
        if self.lib.proc_pidinfo(pid,3,0,ctypes.byref(value),ctypes.sizeof(value)) != ctypes.sizeof(value): return None
        return {key:int(getattr(value,key)) for key in ('pid','ppid','uid','start_seconds','start_microseconds')}

    def parents(self):
        values=(ctypes.c_int*32768)()
        count=self.lib.proc_listallpids(values,ctypes.sizeof(values))
        if count<=0 or count>=len(values): raise RuntimeError('ancestry snapshot unknown')
        return {pid:value['ppid'] for pid in values[:count] if pid>0 for value in [self.identity(pid)] if value is not None}

    def send(self,pid,sig): os.kill(pid,sig)

def child_limits():
    resource.setrlimit(resource.RLIMIT_FSIZE,(2*1024*1024,2*1024*1024))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))

def run(base):
    # No real run is selected by this source packet. Review is exclusive and source-bound.
    command_path=base/'RUN-COMMAND.json'
    command_bytes=command_path.read_bytes()
    command=json.loads(command_bytes)
    pins=json.loads((base/'INPUT-PINS.json').read_bytes())
    review=json.loads((base/'independent-review.json').read_bytes())
    assert review['approved'] is True and review['commandSHA256']==digest(command_bytes) and review['inputs']==pins
    assert review['reviewer'] != 'orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24'
    for path,expected in pins.items(): assert digest(Path(path).read_bytes())==expected
    assert os.statvfs(base).f_bavail*os.statvfs(base).f_frsize>=5375135956
    def usage():
        total=0;largest=0
        for root in command['countingRoots']:
            for directory,_,files in os.walk(root,followlinks=False):
                for file in files:
                    info=(Path(directory)/file).lstat()
                    if stat.S_ISREG(info.st_mode): total+=info.st_size;largest=max(largest,info.st_size)
        return total,largest
    total,largest=usage()
    assert total+32768+8388608<=67108864 and largest<=8388608
    # Native metadata API is instantiated only in the inactive actual entrypoint.
    api=Native()
    intent=dict(attemptId=str(uuid.uuid4()),commandSHA256=digest(command_bytes),inputPinsSHA256=digest(encoded(pins)),state='unknown',relaunchAllowed=False)
    journal=Journal(base/'state/step-journal.bin',intent)
    state=dict(events=[],owned=[],signals=[],capture='',streamSeen=0,exit=None,close=False,state='unknown')
    process=None;selector=selectors.DefaultSelector();tracked={};capture=bytearray();line=bytearray();root=None;stop=None
    def record(event):
        if len(state['events'])>=24: return False
        state['events'].append(event)
        return journal.update(state)
    started=time.monotonic();lowest_free=None
    try:
        if not record(dict(step='S00-durable-before-launch',argv=command['argv'])): return
        process=subprocess.Popen(command['argv'],cwd=command['cwd'],env=command['environment'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=False,preexec_fn=child_limits)
        root=api.identity(process.pid)
        if not root or root['uid']!=os.getuid() or root['ppid']!=os.getpid(): stop='root-ownership-unknown'
        elif record(dict(step='S01-native-root',identity=root)): tracked[root['pid']]=root
        else: stop='root-evidence-unknown'
        for pipe in (process.stdout,process.stderr): os.set_blocking(pipe.fileno(),False);selector.register(pipe,selectors.EVENT_READ)
        sent=set();ack=False
        while time.monotonic()-started<8:
            elapsed=time.monotonic()-started
            free=os.statvfs(base).f_bavail*os.statvfs(base).f_frsize
            lowest_free=free if lowest_free is None else min(free,lowest_free)
            total,largest=usage()
            if free<=5308027092 or total+8388608>67108864 or largest>8388608:
                stop=stop or 'resource-stop'
                if state.get('resourceStop') is None:
                    state['resourceStop']=dict(free=free,used=total,largest=largest,elapsed=elapsed)
                    journal.update(state)
            if root:
                try:
                    parents=api.parents()
                    for pid in parents:
                        value=api.identity(pid)
                        if value and pid not in tracked and owned(value,value,parents,root,os.getpid(),os.getuid()):
                            if len(tracked)>=8: stop=stop or 'ownership-cap';break
                            if record(dict(step='S02-native-descendant',identity=value)): tracked[pid]=value
                            else: stop=stop or 'descendant-evidence-unknown'
                except BaseException as error:
                    stop=stop or 'ancestry-unknown'
                    state['ancestryError']=dict(type=type(error).__name__,errno=getattr(error,'errno',None))
            if journal.failed: stop=stop or 'persistence-unknown'
            for key,_ in selector.select(0.02):
                data=os.read(key.fileobj.fileno(),4096)
                if not data: selector.unregister(key.fileobj);key.fileobj.close();continue
                state['streamSeen']+=len(data)
                capture.extend(data[:max(0,8192-len(capture))])
                state['capture']=base64.b64encode(capture).decode()
                if state['streamSeen']>131072: stop=stop or 'stream-cap'
                if key.fileobj is process.stdout:
                    line.extend(data)
                    if len(line)>8192: stop=stop or 'line-cap';line.clear()
                    while b'\n' in line:
                        raw,_,tail=line.partition(b'\n');line[:]=tail
                        try:
                            event=json.loads(raw)
                            if not record(event): stop=stop or 'event-persistence-unknown'
                            if event.get('step')=='S40-await-durable-parent' and not ack and not stop and root and root['pid'] in tracked:
                                if event['argv'] != command['selectedChildArgv']: raise ValueError('fixed child argv mismatch')
                                if not owned(root,api.identity(root['pid']),api.parents(),root,os.getpid(),os.getuid()): raise ValueError('root incarnation unknown before authorization')
                                if record(dict(step='S49-durable-spawn-authorization',argv=event['argv'])):
                                    process.stdin.write(b'GO\n');process.stdin.flush();process.stdin.close();ack=True
                                else: stop=stop or 'spawn-intent-unknown'
                        except BaseException as error:
                            stop=stop or 'protocol-unknown';state['protocolError']=dict(type=type(error).__name__,errno=getattr(error,'errno',None))
                elif data: stop=stop or 'observer-stderr'
            state['exit']=process.poll()
            for sig,at in ((signal.SIGTERM,6),(signal.SIGKILL,7)):
                if elapsed>=at:
                    for pid,saved in reversed(list(tracked.items())):
                        pair=(pid,int(sig))
                        if pair not in sent and api.identity(pid) is not None:
                            sent.add(pair)
                            state['signals'].append(retire(saved,root,api,os.getuid(),os.getpid(),int(sig),record))
                            journal.update(state)
            if state['exit'] is not None and not selector.get_map(): break
        state['exit']=process.poll()
        state['close']=not bool(selector.get_map())
        state['owned']=list(tracked.values())
        residual=[]
        for saved in tracked.values():
            current=api.identity(saved['pid'])
            if current and incarnation(current)==incarnation(saved): residual.append(current)
        state['residualObserved']=residual
        state['stop']=stop
        state['lowestFree']=lowest_free
        state['elapsed']=time.monotonic()-started
        state['captureSHA256']=digest(capture)
        terminal=next((e for e in reversed(state['events']) if e.get('step')=='S70-observed-terminal'),None)
        state['state']='observed-stdio-success' if not stop and state['exit']==0 and state['close'] and not residual and terminal and terminal['state']['success'] else 'HOLD'
        if not journal.update(state): state['state']='unknown'
    except BaseException as error:
        state['supervisorError']=error_fields(error,'S99-supervisor-error',command['argv'])
        state['state']='unknown'
        state['cleanup']='unknown; exception interrupted observation; no relaunch'
        journal.update(state)
    finally:
        # No blocking wait or speculative signal in an exception path; unknown stays unknown.
        if process is not None: state['exit']=process.poll()
        state['journalFailure']=journal.last_error
        selector.close();journal.close()
        print(json.dumps(dict(state=state['state'],exit=state['exit'],journalFailure=state['journalFailure'],relaunchAllowed=False)))

if __name__=='__main__': run(Path(__file__).resolve().parent)
