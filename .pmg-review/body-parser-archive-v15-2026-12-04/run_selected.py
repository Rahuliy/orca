"""Verified parent snapshot; direct trusted child only, with no retry."""
if 'BOUND' not in globals() or 't' not in globals(): raise ValueError('verified bootstrap required')
import hashlib,json,os,subprocess,time,uuid
P=BOUND.root

def save(name,value):
    if name not in ('parent-intent.json','parent-terminal.json'):raise ValueError('unselected parent receipt')
    payload=(json.dumps(value,sort_keys=True,indent=2)+'\n').encode()
    if len(payload)>8192:raise ValueError('parent receipt cap')
    t.m.budget(len(payload));fd=os.open(P/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as stream:stream.write(payload);stream.flush();os.fsync(stream.fileno())
    fd=os.open(P,os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)

def main():
    t.m.budget(147456)
    attempt=str(uuid.uuid4());command=BOUND.command
    argv=[*command['argv'][:-1],BOUND.binding]
    save('parent-intent.json',{'attempt_id':attempt,'state':'unknown until terminal','relaunch_allowed':False,
        'binding':BOUND.binding,'argv':argv,'cwd':command['cwd'],'environment':command['environment'],
        'independent_review_sha256':BOUND.review_sha256,'budget':t.m.budget(8192)})
    started=time.monotonic();terminal={'attempt_id':attempt,'binding':BOUND.binding,'state':'unknown','relaunch_allowed':False}
    try:
        result=subprocess.run(argv,cwd=command['cwd'],env=command['environment'],stdin=subprocess.DEVNULL,capture_output=True,timeout=20)
        terminal.update(exit_code=result.returncode,stdout_bytes=len(result.stdout),stderr_bytes=len(result.stderr),
            stdout_sha256=hashlib.sha256(result.stdout).hexdigest(),stderr_sha256=hashlib.sha256(result.stderr).hexdigest(),child_reaped=True)
        if len(result.stdout)>16384 or len(result.stderr)>4096:raise ValueError('child capture envelope exceeded')
        terminal['state']='accepted-diagnostic' if result.returncode==0 and t.acquisition_success(attempt) else 'HOLD'
    except subprocess.TimeoutExpired:
        terminal.update(error='child deadline expired; subprocess.run killed and reaped its direct trusted child',child_reaped=True)
    except Exception as error:terminal.update(error_type=type(error).__name__,error=str(error)[:512])
    terminal['elapsed_seconds']=round(time.monotonic()-started,4)
    save('parent-terminal.json',terminal)
    print(json.dumps(terminal,indent=2))
    return 0 if terminal.get('state')=='accepted-diagnostic' and 'error' not in terminal else 1

if __name__=='__main__':raise ValueError('use verified bootstrap entry')
