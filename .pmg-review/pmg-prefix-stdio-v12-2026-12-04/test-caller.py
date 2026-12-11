import importlib.util
import json
import os
from pathlib import Path
from unittest.mock import patch

B=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('receipt_caller',B/'capture-stdio.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
CMD=dict(supervisorArgv=['/literal/python','-I','-B','/literal/supervisor'],cwd='/owned',supervisorEnvironment={'HOME':'/owned','PATH':'/usr/bin:/bin'})
CASES=[]
class Clock:
    def __init__(self):self.value=0
    def now(self):return self.value
class Process:
    pid=12345
    def __init__(self,code=0):self.code=code;self.exited=False;self.wait_error=False;self.waited=0
    def poll(self):return self.code if self.exited else None
    def wait(self,timeout):
        self.waited+=1
        if self.wait_error:raise OSError(1,'injected reap error')
        assert timeout==0 and self.exited
        return self.code
class Channel:
    def __init__(self,process,clock,events,read_error=False,close_error=False):
        self.process=process;self.clock=clock;self.events=list(events);self.done=False;self.read_error=read_error;self.close_error=close_error
    def read(self,timeout):
        self.clock.value+=0.5
        if self.read_error:raise OSError(5,'injected capture read error')
        if self.events:return self.events.pop(0)
        self.done=True;self.process.exited=True;return [('stdout',None),('stderr',None)]
    def closed(self):return self.done
    def close(self):
        if self.close_error:raise OSError(5,'injected close error')
class MemoryRecorder:
    def __init__(self,fail_before=False,fail_capture=False,fail_final=False):
        self.failed=False;self.errors=[];self.updates=[];self.bytes={};self.fail_before=fail_before;self.fail_capture=fail_capture;self.fail_final=fail_final
    def update(self,value):
        self.updates.append(dict(value))
        fail=(self.fail_before and value.get('step')=='C10-before-Popen') or (self.fail_final and 'elapsedSeconds' in value)
        if fail:self.failed=True;self.errors.append({'phase':'mock-status'})
        return not self.failed
    def capture(self,name,value):
        self.bytes[name]=self.bytes.get(name,b'')+value
        if self.fail_capture:self.failed=True;self.errors.append({'phase':'mock-stream'})
        return not self.failed
def fixture(code=0,events=None,record=None,launch_error=None,read_error=False,close_error=False,wait_error=False,never_exit=False,guard_error=False):
    clock=Clock();process=Process(code);process.wait_error=wait_error;record=record or MemoryRecorder();calls=[]
    def launch(*args,**kwargs):
        calls.append((args,kwargs))
        assert args[0]==CMD['supervisorArgv'] and kwargs['env']==CMD['supervisorEnvironment'] and kwargs['cwd']==CMD['cwd']
        if launch_error:raise launch_error
        return process
    def factory(child):
        c=Channel(child,clock,events if events is not None else [[('stdout',b'{"state":"HOLD"}\n')]],read_error,close_error)
        if never_exit:
            def read(timeout):clock.value+=1;return []
            c.read=read
        return c
    count=[]
    def guard(extra=0):
        count.append(extra)
        if guard_error and len(count)>1:raise RuntimeError('injected capacity stop')
    result,streams=m.capture(CMD,record,launch,factory,clock.now,guard)
    return result,streams,process,record,calls
def check(name,fn):fn();CASES.append(dict(name=name,passed=True))
def normal():
    result,streams,p,record,calls=fixture()
    assert result['state']=='captured-direct-exit' and result['observedExit']==0 and result['directParentReaped'] and p.waited==1
    assert streams['stdout']==b'{"state":"HOLD"}\n' and len(calls)==1 and result['signalsSent']==0
    assert record.updates[0]['step']=='C10-before-Popen'
check('normal fixed command direct exit and captured HOLD text do not imply stdio success',normal)
def nonzero():
    result,streams,p,_,_=fixture(code=7)
    assert result['observedExit']==7 and result['exitAuthoritative'] and result['state']=='captured-direct-exit' and streams['stdout']
check('nonzero authoritative child exit survives capture',nonzero)
def no_intent():
    result,_,_,_,calls=fixture(record=MemoryRecorder(fail_before=True));assert not calls and result['state']=='unknown'
check('failed pre-effect recorder prevents Popen',no_intent)
def popen_denial():
    result,_,_,_,calls=fixture(launch_error=OSError(1,'injected EPERM','/literal/python'))
    assert len(calls)==1 and result['parentPid'] is None and result['errors'][0]['errno']==1 and result['errors'][0]['path']=='/literal/python'
check('fake Popen EPERM remains native-field observation without guessing syscall',popen_denial)
def deadline():
    result,_,p,_,calls=fixture(never_exit=True)
    assert result['state']=='unknown' and result['observedExit'] is None and not result['directParentReaped'] and p.waited==0 and len(calls)==1 and result['elapsedSeconds']==15
check('deadline consumes one fake attempt with no signal or retry',deadline)
def flood():
    result,streams,_,_,calls=fixture(events=[[('stdout',b'x'*65537)]])
    assert result['retainedBytes']==65536 and len(streams['stdout'])==65536 and result['seenBytes']==65537 and result['state']=='unknown' and len(calls)==1
check('combined stream cutoff retains cap and explicit unknown',flood)
def final_failure():
    result,streams,_,_,_=fixture(record=MemoryRecorder(fail_final=True))
    assert result['state']=='unknown' and result['observedExit']==0 and result['exitAuthoritative'] and streams['stdout'] and result['recorderFailed']
check('final recorder failure preserves real exit and bounded stream in memory',final_failure)
def stream_failure():
    result,streams,_,_,_=fixture(record=MemoryRecorder(fail_capture=True))
    assert result['state']=='unknown' and result['observedExit']==0 and streams['stdout'] and result['recorderFailed']
check('capture persistence failure preserves observation but never claims durable completion',stream_failure)
def read_failure():
    result,_,_,_,_=fixture(read_error=True);assert result['state']=='unknown' and result['errors'][0]['phase']=='capture'
check('capture exception cannot become successful cleanup',read_failure)
def close_failure():
    result,streams,_,_,_=fixture(close_error=True);assert result['observedExit']==0 and result['state']=='unknown' and streams['stdout']
check('close exception does not discard observed exit or streams',close_failure)
def reap_failure():
    result,streams,_,_,_=fixture(wait_error=True);assert result['observedExit']==0 and result['exitAuthoritative'] is False and result['state']=='unknown' and streams['stdout']
check('reap failure retains observed exit but withholds authoritative reaping',reap_failure)
def capacity():
    result,_,_,_,calls=fixture(guard_error=True);assert len(calls)==1 and result['state']=='unknown' and result['signalsSent']==0
check('post-launch capacity stop stays unknown and never signals',capacity)

def real_recorder():
    path=m.P/'caller-synthetic';intent=dict(invocationId='source-free-synthetic',command='fake; no launch')
    recorder=m.Recorder(path,intent)
    try:
        initial=os.pread(recorder.fds['status.bin'],m.SLOT,0)
        assert recorder.capture('stdout',b'source-free-capture') and recorder.update(dict(state='synthetic-observed',exit=0))
        assert os.pread(recorder.fds['status.bin'],m.SLOT,0)==initial
        assert sum(p.stat().st_size for p in path.iterdir())<=176128
        try:m.Recorder(path,intent);assert False
        except FileExistsError:pass
        with patch.object(m.os,'pwrite',side_effect=OSError(28,'injected ENOSPC')):
            assert recorder.update(dict(state='unpersisted')) is False
        assert recorder.failed and os.pread(recorder.fds['status.bin'],m.SLOT,0)==initial
        recorder.save('terminal.json',dict(state='unknown',source='synthetic',relaunchAllowed=False))
    finally:recorder.close()
check('real owned fixed-size recorder with injected ENOSPC and exclusive no-relaunch',real_recorder)
print(json.dumps(dict(cases=CASES,count=len(CASES),scope='Fake Popen, clock, pipe, reap and process errors only. One real new owned synthetic recorder filesystem exercises fixed storage, readback, fsync, exclusivity and injected ENOSPC. No selected supervisor, Native API or other child/control executed.')))
