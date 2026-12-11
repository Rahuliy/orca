import importlib.util,json,os
from pathlib import Path
from unittest.mock import patch
B=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('snapshots',B/'load-snapshots.py');loader=importlib.util.module_from_spec(spec);spec.loader.exec_module(loader);m=loader.load();core=m['worker']
CONFIG=json.loads((B/'WORKER-CONFIG.json').read_bytes());CASES=[]
def check(name,fn):
    fn();CASES.append(dict(name=name,passed=True));print(json.dumps(dict(case=CASES[-1])),flush=True)
class Recorder:
    def __init__(self,fail=None):self.fail=fail;self.log=[]
    def update(self,v):
        self.log.append(json.loads(json.dumps(v)))
        return not(self.fail=='go' and v.get('go')) and self.fail!='all'
    def capture(self,n,v):return self.fail!='capture'
class Input:
    def __init__(self,record):self.sent=[];self.record=record
    def write(self,v):
        assert self.record.log[-1]['go'] is True and self.record.log[-1]['authorization'];self.sent.append(v)
    def flush(self):pass
    def close(self):pass
class Process:
    pid=42
    def __init__(self,record):self.stdin=Input(record);self.exited=False;self.waited=0
    def poll(self):return 0 if self.exited else None
    def wait(self,timeout):assert self.exited and timeout==0;self.waited+=1;return 0
EVENTS=[{'step':'W05-await-durable-go'},{'step':'W10-before-Worker','filename':CONFIG['childPath']},{'step':'W20-online','createdThreadId':7},{'step':'W30-message','matched':True},{'step':'W70-exit','code':0,'success':True}]
class Channel:
    def __init__(self,p,events):self.p=p;self.events=list(events);self.done=False
    def read(self,t):
        if self.events:return [('stdout',(json.dumps(self.events.pop(0))+'\n').encode())]
        self.done=True;self.p.exited=True;return [('stdout',None),('stderr',None)]
    def closed(self):return self.done
    def close(self):pass
def run(events=EVENTS,record=None,never=False):
    record=record or Recorder();p=Process(record);calls=[];tick=[0]
    def now():tick[0]+=0.1;return tick[0]
    def spawn(argv,**kw):calls.append(argv);assert argv==CONFIG['argv'] and kw['env']==CONFIG['environment'];return p
    def pipes(child):
        c=Channel(child,events)
        if never:c.read=lambda t:[]
        return c
    result=core.run(CONFIG,record,spawn=spawn,channels=pipes,clock=now)
    return result,p,calls
def positive():
    result,p,calls=run();assert result['state']=='synthetic-worker-observed' and p.stdin.sent==[b'GO\n'] and len(calls)==1 and result['reaped']
check('fake exact child plus durable ready authorization before one GO',positive)
def go_failure():
    result,p,calls=run(record=Recorder('go'));assert result['state']=='unknown' and p.stdin.sent==[] and len(calls)==1
check('GO persistence failure withholds GO after fake process start',go_failure)
def initial_failure():
    result,p,calls=run(record=Recorder('all'));assert result['state']=='unknown' and calls==[]
check('initial unknown failure prevents fake process',initial_failure)
for label,events in [('missing-ready',EVENTS[1:]),('out-of-order',[EVENTS[-1]]+EVENTS[:-1]),('duplicate-ready',[EVENTS[0]]+EVENTS),('native-error',[EVENTS[0],{'step':'W60-error','error':{'code':'EPERM','syscall':None}}]+EVENTS[1:]),('retirement',[EVENTS[0],{'step':'W80-owned-handle-terminate'}]+EVENTS[1:])]:
    def refused(events=events):result,_,_=run(events);assert result['state']=='unknown'
    check(label+' cannot become Worker success',refused)
def timeout():result,p,calls=run(never=True);assert result['state']=='unknown' and not result['reaped'] and p.stdin.sent==[] and len(calls)==1
check('fake controller deadline stays unknown without signal or retry',timeout)
def overrun():
    result,p,calls=run(events=[{'step':'W05-await-durable-go'},{'step':'oversize','payload':'x'*32768}]);assert result['state']=='unknown' and result['seen']>32768 and len(calls)==1
check('selected 32KiB parent-event ceiling refuses fake oversize',overrun)
def fs():
    parent=m['recorder'].P/'worker-fixtures-final';parent.mkdir(mode=0o700,exist_ok=False)
    attempt=m['caller'].WorkerAttempt(parent/'owned','original-worker-fixture');record=[];tick=[0]
    p=Process(Recorder())
    # GO audit refers to the real status snapshot, checked by the controller before write.
    p.stdin.write=lambda value:record.append(value)
    def now():tick[0]+=0.1;return tick[0]
    result=attempt.run(spawn=lambda *a,**k:p,channels=lambda child:Channel(child,EVENTS),clock=now)
    assert result['state']=='synthetic-worker-observed' and record==[b'GO\n']
    assert attempt.run(spawn=lambda *a,**k:(_ for _ in ()).throw(AssertionError('relaunch')),channels=None,clock=now)['state']=='unknown'
    assert m['caller'].WorkerAttempt.recover('original-worker-fixture')['relaunchAllowed'] is False
    actual=os.fsync
    with patch.object(m['recorder'].os,'fsync',side_effect=OSError(5,'injected parent publication failure')):
        hold=m['caller'].WorkerAttempt(parent/'fault','original-fault').run(spawn=lambda *a,**k:(_ for _ in ()).throw(AssertionError('launch')),channels=None,clock=now)
    assert hold['state']=='unknown'
check('real durable publication/GO/terminal filesystem with fake executor and parent fault',fs)
print(json.dumps(dict(cases=CASES,count=len(CASES),scope='Fake process/Worker event pipes/clock/reap only; one real owned publication/receipt fixture and injected parent fsync failure. No native Popen/Worker/fork/IPC/store fixture.')))
