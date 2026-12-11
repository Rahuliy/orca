import hashlib,importlib.util,json,os,sys,types
from pathlib import Path
from unittest.mock import patch
B=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('worker_loader',B/'worker-loader.py');loader=importlib.util.module_from_spec(spec);spec.loader.exec_module(loader)
CONFIG_BYTES=(B/'WORKER-CONFIG.json').read_bytes();BINDING=hashlib.sha256(CONFIG_BYTES).hexdigest()
modules=loader.load(BINDING);CONFIG=modules['config'];CONTROLLER=modules['controller'];CASES=[]
def check(name,fn):
    if sys.argv[1:]==['--filesystem-only'] and not name.startswith('owned filesystem'):return
    if sys.argv[1:]==['--gate-and-binding-only'] and not name.startswith(('unavailable execution','real controller partial-ready','wrong whole config')):return
    fn();CASES.append(dict(name=name,passed=True));print(json.dumps(dict(case=CASES[-1])),flush=True)
class Recorder:
    def __init__(self,fail=None):self.fail=fail;self.log=[];self.offsets={}
    def update(self,value):
        self.log.append(json.loads(json.dumps(value)))
        if self.fail=='raise':raise OSError(5,'injected status')
        return self.fail!='all' and not(self.fail=='go' and value.get('go'))
    def capture(self,name,value):return self.fail!='capture'
class Writer:
    def __init__(self,recorder,mode=None):self.recorder=recorder;self.value=b'';self.mode=mode;self.closed=False
    def write(self,value):
        assert self.recorder.log[-1].get('authorization') and self.recorder.log[-1]['go']
        if self.mode=='zero':return 0
        if self.mode=='unknown':return None
        if self.mode=='throw':raise OSError(5,'partial GO unknown')
        count=1 if self.mode=='partial' else len(value);self.value+=value[:count];return count
    def flush(self):
        if self.mode=='flush':raise OSError(5,'GO flush unknown')
    def close(self):self.closed=True
class Process:
    pid=42
    def __init__(self,recorder,writer_mode=None):self.stdin=Writer(recorder,writer_mode);self.exited=False;self.waits=0
    def poll(self):return 0 if self.exited else None
    def wait(self,timeout):assert self.exited and timeout==0;self.waits+=1;return 0
    def kill(self):raise AssertionError('unselected PID signal')
EVENTS=[dict(step='W05-await-durable-go',configSHA256=BINDING,childPath=CONFIG['childPath']),dict(step='W10-before-Worker',filename=CONFIG['childPath']),dict(step='W20-online',createdThreadId=7),dict(step='W30-message',matched=True),dict(step='W70-exit',code=0,success=True)]
def encoded(events):return [(json.dumps(value)+'\n').encode() for value in events]
class Channel:
    def __init__(self,process,chunks,never=False,close_error=False):self.process=process;self.chunks=list(chunks);self.done=False;self.never=never;self.close_error=close_error
    def read(self,timeout):
        if self.never:return []
        if self.chunks:return [('stdout',self.chunks.pop(0))]
        self.process.exited=True;self.done=True;return [('stdout',None),('stderr',None)]
    def closed(self):return self.done
    def close(self):
        if self.close_error:raise OSError(5,'injected close')
def run(chunks=None,recorder=None,writer_mode=None,never=False,close_error=False):
    recorder=recorder or Recorder();process=Process(recorder,writer_mode);calls=[];tick=[0]
    def clock():tick[0]+=.1;return tick[0]
    def spawn(argv,**kwargs):
        assert argv==CONFIG['argv'] and kwargs['env']==CONFIG['environment'] and kwargs['cwd']==CONFIG['cwd'];calls.append(argv);return process
    result=CONTROLLER.run(CONFIG,recorder,spawn=spawn,channels=lambda child:Channel(child,encoded(EVENTS) if chunks is None else chunks,never,close_error),clock=clock,expected_binding=BINDING)
    return result,process,calls,recorder
def positive():
    values=encoded(EVENTS);chunks=[values[0][:3],values[0][3:]]+values[1:]
    result,process,calls,_=run(chunks,writer_mode='partial')
    assert result['state']=='synthetic-worker-observed' and result['reaped'] and process.waits==1 and process.stdin.value==b'GO\n' and len(calls)==1
check('real controller partial-ready/partial-write handshake and original-handle reap with fake pipes',positive)
for label,chunks in [('malformed',[b'{\n']),('nonobject',[b'[]\n']),('wrong-source',encoded([dict(EVENTS[0],configSHA256='wrong')])),('wrong-child',encoded([dict(EVENTS[0],childPath='wrong')])),('repeated-ready',encoded([EVENTS[0]]+EVENTS)),('out-of-order',encoded([EVENTS[0],EVENTS[2]])),('line-cap',[b'x'*4097]),('stream-cap',[b'x'*32769]),('partial-eof',[encoded(EVENTS)[0][:-1]])]:
    def refused(chunks=chunks,label=label):
        result,process,calls,recorder=run(chunks);assert result['state']=='unknown' and len(calls)==1
        if label in ('wrong-source','wrong-child','malformed','nonobject','line-cap','stream-cap','partial-eof'):assert process.stdin.value==b''
        if label=='repeated-ready':assert process.stdin.value==b'GO\n'
        assert recorder.log[-1]['errors']
    check(label+' stays unknown with no fresh launch',refused)
for failure in ['all','go','capture','raise']:
    def receipt_failure(failure=failure):
        result,process,calls,_=run(recorder=Recorder(failure));assert result['state']=='unknown' and process.stdin.value==b''
        if failure in ('all','raise'):assert not calls
    check(failure+' receipt failure prevents unconfirmed GO',receipt_failure)
for mode in ['zero','unknown','throw','flush']:
    def go_failure(mode=mode):
        result,_,calls,_=run(writer_mode=mode);assert result['state']=='unknown' and len(calls)==1
    check(mode+' GO write/flush failure consumes the original attempt',go_failure)
def deadline():
    result,process,calls,_=run(never=True);assert result['state']=='unknown' and not result['reaped'] and len(calls)==1 and process.stdin.value==b''
check('deadline retains unknown without a signal or invented cleanup',deadline)
def close_failure():
    result,process,_,recorder=run(close_error=True);assert result['state']=='unknown' and result['reaped'] and recorder.log[-1]['errors'][-1]['phase']=='pipe-close'
check('pipe close error does not discard captured exit or final error receipt',close_failure)
def input_bindings():
    for asked in ['WORKER-CONFIG.json','worker-controller.py','worker-entry.cjs']:
        def changed(path,cap):return b'{}' if Path(path).name==asked else loader.read(path,cap)
        try:loader.load(BINDING,reader=changed);raise AssertionError('tampered graph executed')
        except ValueError:pass
    assert modules['caller'].WorkerAttempt.recover('lost-original')['relaunchAllowed'] is False
check('wrong whole config/helper/entry graph refuses before execution; restart never rearms',input_bindings)
def pipe_adapter():
    class File:
        def __init__(self,fd):self.fd=fd;self.closed=False
        def fileno(self):return self.fd
        def close(self):self.closed=True
    process=types.SimpleNamespace(stdout=File(47),stderr=File(48));registered={};seen=[]
    class Selector:
        def register(self,file,event,data):registered[file.fd]=types.SimpleNamespace(fileobj=file,fd=file.fd,data=data)
        def unregister(self,file):registered.pop(file.fd)
        def select(self,timeout):return [(key,None) for key in list(registered.values())]
        def get_map(self):return registered
        def close(self):pass
    reads={47:[b'partial',b''],48:[b'']}
    pipes=modules['recorder'].Pipes(process,selector_factory=Selector,set_blocking=lambda fd,value:seen.append((fd,value)),read=lambda fd,cap:reads[fd].pop(0))
    assert pipes.read(.1)==[('stdout',b'partial'),('stderr',None)]
    assert pipes.read(.1)==[('stdout',None)] and pipes.closed();pipes.close()
    assert seen==[(47,False),(48,False)] and process.stdout.closed and process.stderr.closed
check('real pipe adapter logic with injected selector/read/nonblocking syscalls; no native descriptors',pipe_adapter)
def gate():
    try:loader.release();raise AssertionError('absent native execution gate accepted')
    except FileNotFoundError:pass
    original=dict(reviewApproved=True,executionSelected=True,reviewer='synthetic-independent-reviewer',selectionRef='msg_synthetic_future_only',invocationId='synthetic-original',configSHA256=BINDING)
    for change in [dict(reviewApproved=False),dict(executionSelected=False),dict(reviewer='orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24'),dict(selectionRef='msg_c0f9a2d795e6'),dict(invocationId='')]:
        try:loader.release(reader=lambda path,cap:json.dumps(dict(original,**change)).encode());raise AssertionError('unselected native gate')
        except ValueError:pass
    assert loader.release(reader=lambda path,cap:json.dumps(original).encode())['invocationId']=='synthetic-original'
check('unavailable execution selection and source-review-only/current-stage/self gate refuse',gate)
def filesystem():
    parent=modules['recorder'].P/'worker-synthetic-corrected';parent.mkdir(mode=0o700)
    attempt=modules['caller'].WorkerAttempt(parent/'owned','v15-original-synthetic-corrected');tick=[0];process=Process(Recorder());sent=[]
    def write(value):
        slot=(parent/'owned/status.bin').read_bytes()[16384:].split(b'\n',1)[0]
        envelope=json.loads(slot);payload=envelope['payload']
        assert hashlib.sha256(payload.encode()).hexdigest()==envelope['sha256']
        observed=json.loads(payload)['observation'];assert observed['authorization'] and observed['go']
        sent.append(value);return len(value)
    process.stdin.write=write
    def now():tick[0]+=.1;return tick[0]
    result=attempt.run(spawn=lambda *a,**kw:process,pipes=lambda child:Channel(child,encoded(EVENTS)),clock=now)
    assert result['state']=='synthetic-worker-observed' and sent==[b'GO\n']
    forbidden=lambda *a,**kw:(_ for _ in ()).throw(AssertionError('fresh process forbidden'))
    assert attempt.run(spawn=forbidden,pipes=None,clock=now)['state']=='unknown'
    assert modules['caller'].WorkerAttempt(parent/'owned','v15-original-synthetic-corrected').run(spawn=forbidden,pipes=None,clock=now)['state']=='unknown'
    with patch.object(modules['recorder'].os,'fsync',side_effect=OSError(5,'synthetic publication fault')):
        result=modules['caller'].WorkerAttempt(parent/'publication-fault','v15-fault').run(spawn=forbidden,pipes=None,clock=now)
    assert result['state']=='unknown'
    with patch.object(modules['recorder'].Recorder,'save',side_effect=OSError(5,'synthetic receipt open')):
        result=modules['caller'].WorkerAttempt(parent/'intent-fault','v15-intent-fault').run(spawn=forbidden,pipes=None,clock=now)
    assert result['state']=='unknown'
check('owned filesystem publication/GO/terminal and failure/restart proofs with fake executor only',filesystem)
print(json.dumps(dict(count=len(CASES),cases=CASES,configSHA256=BINDING,scope='Actual verified loader/caller/controller/pipe algorithms, fake process/read/selector/clock; one real owned receipt store and targeted filesystem faults; native_spawn/native_pipes not called, no native process/Worker/thread/store/RPC.')))
