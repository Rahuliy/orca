import importlib.util
import json
import os
from pathlib import Path
import stat
from unittest.mock import patch

B=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('caller_loader',B/'caller-loader.py')
loader=importlib.util.module_from_spec(spec);spec.loader.exec_module(loader);m=loader.load()
ROOT=m.P/'publication-synthetic';ROOT.mkdir(mode=0o700,exist_ok=False)
COMMAND=dict(supervisorArgv=['/fixed/source-free-supervisor'],cwd='/fixed/private',supervisorEnvironment={'HOME':'/fixed/private','PATH':'/usr/bin:/bin'})
RESULTS=[]
def check(name,fn):fn();RESULTS.append(dict(name=name,passed=True))
class Process:
    pid=111
    def poll(self):return 0
    def wait(self,timeout):assert timeout==0;return 0
class Channels:
    def __init__(self,process):self.done=False
    def read(self,timeout):self.done=True;return [('stdout',b'source-free\n'),('stdout',None),('stderr',None)]
    def closed(self):return self.done
    def close(self):pass
def invoke(name,on_launch=None):
    calls=[];clock=[0]
    attempt=m.SourceOnlyAttempt(ROOT/name,dict(invocationId='original-'+name,commandSHA256='synthetic-bound-command'))
    def fake(*args,**kwargs):
        if on_launch:on_launch()
        calls.append(dict(argv=args[0],kwargs=sorted(kwargs)));return Process()
    def now():clock[0]+=0.01;return clock[0]
    result=attempt.run(COMMAND,executor=fake,channels=Channels,clock=now)
    return attempt,calls,result,fake,now
def positive():
    trace=[];launch_at=[];actual=os.fsync
    def fsync(fd):
        info=os.fstat(fd);trace.append((info.st_dev,info.st_ino,stat.S_ISDIR(info.st_mode)));return actual(fd)
    with patch.object(m.os,'fsync',side_effect=fsync):attempt,calls,result,fake,now=invoke('positive',lambda:launch_at.append(len(trace)))
    assert result['state']=='captured-direct-exit' and len(calls)==1
    claim=ROOT/'positive.intent.json';directory=ROOT/'positive'
    assert json.loads(claim.read_bytes())['state']=='unknown'
    parent=ROOT.stat();child=directory.stat();claim_identity=claim.stat()
    parent_sync=[i for i,row in enumerate(trace) if row[:2]==(parent.st_dev,parent.st_ino)]
    child_sync=[i for i,row in enumerate(trace) if row[:2]==(child.st_dev,child.st_ino)]
    claim_sync=[i for i,row in enumerate(trace) if row[:2]==(claim_identity.st_dev,claim_identity.st_ino)]
    assert min(claim_sync)<min(child_sync)<next(i for i in parent_sync if i>min(child_sync))
    assert next(i for i in parent_sync if i>min(child_sync))<launch_at[0]
    assert attempt.run(COMMAND,executor=fake,channels=Channels,clock=now)['state']=='unknown' and len(calls)==1
    assert m.SourceOnlyAttempt.recover(directory,'original-positive')['state']=='unknown'
check('real parent/ancestor/child/immutable-claim fsync precedes one fake executor and never rearms',positive)

# Directory, parent and intent failures cover every changed publication phase;
# final directory sync exercises fixed capture allocation before fake execution.
for index in list(range(1,11))+[15]:
    def fail_at(index=index):
        actual=os.fsync;count=[0]
        def fsync(fd):
            count[0]+=1
            if count[0]==index:raise OSError(5,'injected publication sync boundary')
            return actual(fd)
        with patch.object(m.os,'fsync',side_effect=fsync):attempt,calls,result,fake,now=invoke('sync-'+str(index))
        assert result['state']=='unknown' and calls==[] and count[0]>=index
        assert attempt.run(COMMAND,executor=fake,channels=Channels,clock=now)['state']=='unknown' and calls==[]
        assert m.SourceOnlyAttempt.recover(attempt.path,attempt.intent['invocationId'])['relaunchAllowed'] is False
    check('fsync phase '+str(index)+' refuses before fake launch and holds after fault clears',fail_at)
def intent_readback():
    actual=os.pread
    with patch.object(m.os,'pread',side_effect=lambda fd,size,offset:b'corrupt'):
        attempt,calls,result,_,_=invoke('intent-readback')
    assert result['state']=='unknown' and calls==[] and (ROOT/'intent-readback.intent.json').exists()
check('actual initial intent readback mismatch holds before directory/effect',intent_readback)
def intent_write_failure():
    with patch.object(m.os,'write',side_effect=OSError(28,'injected ENOSPC')):attempt,calls,result,_,_=invoke('intent-write')
    assert result['state']=='unknown' and calls==[]
check('actual immutable intent write failure has no fake launch',intent_write_failure)
def existing_target():
    path=ROOT/'foreign';path.mkdir(mode=0o700);(path/'foreign.bin').write_bytes(b'source-free-foreign')
    attempt,calls,result,_,_=invoke('foreign')
    assert not calls and result['state']=='unknown' and (path/'foreign.bin').read_bytes()==b'source-free-foreign'
check('exclusive leaf publication preserves preexisting foreign output',existing_target)
def symlink_parent():
    real=ROOT/'parent-real';real.mkdir(mode=0o700);link=ROOT/'parent-link';link.symlink_to(real,target_is_directory=True)
    attempt=m.SourceOnlyAttempt(link/'leaf',dict(invocationId='original-link'));calls=[]
    result=attempt.run(COMMAND,executor=lambda *a,**k:calls.append(1),channels=Channels,clock=lambda:0)
    assert result['state']=='unknown' and not calls and not list(real.iterdir())
check('no-follow parent traversal refuses symlink without target writes',symlink_parent)
def public_parent():
    parent=ROOT/'public-parent';parent.mkdir(mode=0o755)
    attempt=m.SourceOnlyAttempt(parent/'leaf',dict(invocationId='original-public'));calls=[]
    result=attempt.run(COMMAND,executor=lambda *a,**k:calls.append(1),channels=Channels,clock=lambda:0)
    assert result['state']=='unknown' and not calls and not list(parent.iterdir())
check('nonprivate owned parent cannot authorize execution',public_parent)
def missing_identity():
    try:m.SourceOnlyAttempt(ROOT/'lost-id',{});assert False
    except ValueError:pass
    assert not (ROOT/'lost-id').exists() and m.SourceOnlyAttempt.recover(ROOT/'lost-id')['state']=='unknown'
check('lost original identity stays unknown with no regenerated attempt',missing_identity)
def terminal_failure():
    actual=m.Recorder.save
    def save(self,name,value):
        if name=='terminal.json':raise OSError(28,'injected terminal persistence fault')
        return actual(self,name,value)
    with patch.object(m.Recorder,'save',save):attempt,calls,result,fake,now=invoke('terminal-failure')
    assert result['state']=='unknown' and len(calls)==1
    assert attempt.run(COMMAND,executor=fake,channels=Channels,clock=now)['state']=='unknown' and len(calls)==1
check('post-fake terminal failure consumes original attempt and never relaunches',terminal_failure)
def directory_replaced():
    actual=m.Recorder.update;foreign=b'source-free-foreign-replacement'
    def update(self,value):
        if value.get('step')=='C10-before-Popen':
            self.path.rename(ROOT/'owned-renamed');self.path.mkdir(mode=0o700);(self.path/'foreign.bin').write_bytes(foreign)
        return actual(self,value)
    with patch.object(m.Recorder,'update',update):attempt,calls,result,_,_=invoke('replaced')
    assert result['state']=='unknown' and calls==[] and (ROOT/'replaced/foreign.bin').read_bytes()==foreign
    assert sorted(path.name for path in (ROOT/'replaced').iterdir())==['foreign.bin']
check('directory incarnation change before fake launch preserves foreign replacement and holds',directory_replaced)
print(json.dumps(dict(cases=RESULTS,count=len(RESULTS),scope='Real new owned filesystem publication/receipt paths; injected filesystem faults and fake process/executor/clock/pipe/reap only. No actual Node, Popen, thread, fork, IPC, SQLite or native fixture. Crash recovery is conservatively unknown, not inferred from visible files.')))
