"""Receipt-only original-handle capture for the one reviewed archive parent."""
if 'BOUND' not in globals() or 'RECORDER' not in globals():raise ValueError('verified whole bundle required')
import hashlib,json,os,stat,time,uuid
from pathlib import Path
P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v15-2026-12-04')
def selected(recorder,*,launch,pipes,clock):
    command=dict(supervisorArgv=BOUND.command['parent_argv'],cwd=BOUND.command['cwd'],supervisorEnvironment=BOUND.command['environment'])
    return RECORDER.capture(command,recorder,launch=launch,pipes=pipes,now=clock,guard=BOUND.load('stage-budget.py').guard)
def sync_candidate(root=None,anchor=None):
    root=BOUND.root if root is None else Path(root)
    anchor=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action') if anchor is None else Path(anchor)
    parent=os.open(anchor,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);current=anchor
    try:
        for component in root.relative_to(anchor).parts:
            following=os.open(component,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent)
            try:
                current=current/component;opened=os.fstat(following);named=current.lstat()
                if not stat.S_ISDIR(named.st_mode) or opened.st_uid!=os.getuid() or (opened.st_dev,opened.st_ino)!=(named.st_dev,named.st_ino) or opened.st_dev!=os.fstat(parent).st_dev:raise ValueError('candidate directory identity changed')
                if current==root and stat.S_IMODE(opened.st_mode)!=0o700:raise ValueError('private candidate required')
                os.fsync(following);os.fsync(parent)
            except BaseException:os.close(following);raise
            os.close(parent);parent=following
    finally:os.close(parent)
def main():
    BOUND.load('parser.py').budget(147456)
    RECORDER.resource_guard(393216)
    sync_candidate()
    for name in ['parent-intent.json','parent-terminal.json','acquisition-intent.json','acquisition-terminal.json','actual-inspection']:
        if os.path.lexists(BOUND.root/name):raise ValueError('consumed or unknown archive attempt; no relaunch')
    if os.path.lexists(P/'archive-caller-actual') or os.path.lexists(P/'archive-caller-actual.intent.json'):
        raise ValueError('original caller already consumed; no relaunch')
    intent=dict(invocationId=str(uuid.uuid4()),binding=BOUND.binding,reviewSHA256=BOUND.review_sha256,argv=BOUND.command['parent_argv'],cwd=BOUND.command['cwd'],environment=BOUND.command['environment'],scope='capture only; no PID/group signal or descendant containment',deadlineSeconds=30,combinedStreamsCap=65536)
    recorder=RECORDER.Recorder(P/'archive-caller-actual',intent)
    try:
        result,_=selected(recorder,launch=RECORDER.subprocess.Popen,pipes=RECORDER.Pipes,clock=time.monotonic)
        result.update(invocationId=intent['invocationId'],binding=BOUND.binding,archiveState='unknown')
        try:
            raw=RECORDER.regular_read(BOUND.root/'parent-terminal.json',8192);parent=json.loads(raw)
            if parent.get('binding')!=BOUND.binding or not parent.get('attempt_id') or parent.get('relaunch_allowed') is not False:raise ValueError('parent receipt identity mismatch')
            result.update(archiveState=parent.get('state','unknown'),parentTerminalSHA256=hashlib.sha256(raw).hexdigest(),parentAttemptId=parent['attempt_id'])
        except BaseException as error:
            result['archiveReceiptError']=RECORDER.error_fields(error,'read-parent-terminal')
        try:recorder.save('terminal.json',result)
        except BaseException as error:result.update(state='unknown',terminalPersistenceError=RECORDER.error_fields(error,'terminal-save'))
        print(json.dumps(result))
        return 0 if result['state']=='captured-direct-exit' and result['observedExit']==0 and result['archiveState']=='accepted-diagnostic' else 1
    finally:recorder.close()
