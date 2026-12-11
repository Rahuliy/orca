import hashlib,importlib.util,json,sys,types
from pathlib import Path
P=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('bootstrap',P/'bootstrap.py');b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
snapshots={name:(P/name).read_bytes() for name in ('bootstrap.py','run_selected.py',*b.SOURCE_NAMES)}
command=b.expected_command(P)
review=dict(reviewer='synthetic-independent-reviewer',evidence='in-memory only',decision='approved-one-body-parser-archive-diagnostic',selection_sha256=b.SELECTION_SHA,source_sha256={name:b.digest(snapshots[name]) for name in b.SOURCE_NAMES},bootstrap_sha256=b.digest(snapshots['bootstrap.py']),parent_sha256=b.digest(snapshots['run_selected.py']),run_command_sha256=b.digest((P/'RUN-COMMAND.json').read_bytes()),runtime_pins_sha256=b.digest((P/'RUNTIME-PINS.json').read_bytes()))
def reader(root,name,cap):return json.dumps(review).encode() if name=='independent-review.json' else b.read_snapshot(root,name,cap)
bundle=b.verify(P,reader=reader);capture=bundle.load('capture.py');CASES=[]
class Recorder:
    def __init__(self,fail=None):self.failed=False;self.errors=[];self.log=[];self.fail=fail
    def update(self,value):
        self.log.append(json.loads(json.dumps(value)))
        if self.fail=='before' and value.get('step')=='C10-before-Popen':self.failed=True;return False
        if self.fail=='after' and value.get('step')=='C20-direct-Popen-handle':self.failed=True;return False
        if self.fail=='terminal' and 'state' in value:self.failed=True;return False
        return not self.failed
    def capture(self,name,value):
        if self.fail=='stream':self.failed=True
        return not self.failed
class Process:
    pid=42
    def __init__(self,exit=0):self.done=False;self.exit=exit;self.waited=0
    def poll(self):return self.exit if self.done else None
    def wait(self,timeout):assert self.done and timeout==0;self.waited+=1;return self.exit
class Pipes:
    def __init__(self,process,mode):self.process=process;self.mode=mode;self.index=0;self.done=False
    def read(self,timeout):
        self.index+=1
        if self.mode=='timeout':return []
        if self.mode=='error':raise OSError(1,'injected EPERM-like read')
        if self.index==1:return [('stdout',b'x'*65537 if self.mode=='flood' else b'bounded parent output')]
        self.process.done=True;self.done=True;return [('stdout',None),('stderr',None)]
    def closed(self):return self.done
    def close(self):
        if self.mode=='close':raise OSError(5,'injected close')
def run(mode='normal',fail=None,exit=0):
    recorder=Recorder(fail);process=Process(exit);called=[];tick=[0]
    def clock():tick[0]+=5 if mode=='timeout' else .1;return tick[0]
    def launch(argv,**kwargs):
        assert recorder.log[-1]['step']=='C10-before-Popen'
        assert argv==command['parent_argv'] and kwargs['env']==command['environment'] and kwargs['cwd']==command['cwd']
        called.append(argv);return process
    result,streams=capture.selected(recorder,launch=launch,pipes=lambda p:Pipes(p,mode),clock=clock)
    return result,streams,process,called
def check(name,fn):
    if sys.argv[1:]==['--tamper-only'] and not name.startswith('tampered'):return
    fn();CASES.append(dict(name=name,passed=True))
def normal():
    result,streams,process,calls=run();assert result['state']=='captured-direct-exit' and result['directParentReaped'] and process.waited==1 and len(calls)==1 and streams['stdout']==b'bounded parent output'
check('exact literal parent launch, authoritative original-handle exit and bounded capture',normal)
def nonzero():
    result,_,_,_=run(exit=1);assert result['state']=='captured-direct-exit' and result['observedExit']==1
check('authoritative nonzero exit is captured, never parser acceptance',nonzero)
for failure in ['before','after','stream','terminal']:
    def refusal(failure=failure):
        result,_,_,calls=run(fail=failure);assert result['state']=='unknown'
        if failure=='before':assert not calls
    check(failure+' caller receipt failure retains unknown',refusal)
for mode in ['timeout','error','flood','close']:
    def refusal(mode=mode):
        result,streams,_,calls=run(mode);assert result['state']=='unknown' and len(calls)==1 and sum(map(len,streams.values()))<=65536 and result['signalsSent']==0 and result['relaunchAllowed'] is False
    check(mode+' caller observation remains bounded unknown without signals or retry',refusal)
for name in ['capture.py','receipt-recorder.py','directory-publication.py']:
    def bad_helper(name=name):
        def changed(root,asked,cap):return b'raise AssertionError("unverified helper executed")' if asked==name else reader(root,asked,cap)
        try:b.verify(P,reader=changed);raise AssertionError('bad helper accepted')
        except ValueError:pass
    check('tampered '+name+' refuses before helper execution or markers',bad_helper)
assert not(P/'independent-review.json').exists()
assert not(P/'parent-intent.json').exists() and not(P/'acquisition-intent.json').exists()
print(json.dumps(dict(count=len(CASES),cases=CASES,scope='Actual reviewed snapshot bootstrap and new receipt-only capture composition; fake Popen/pipe/clock/recorder only; no actual adapter, parent, HTTP or review/attempt marker.')))
