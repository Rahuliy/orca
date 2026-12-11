"""Reviewed parent with a hard 20-second child deadline; no transport fallback."""
import hashlib,importlib.util,json,os,pathlib,subprocess,sys,time
P=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('selected_express_transport',P/'transport.py')
t=importlib.util.module_from_spec(spec);spec.loader.exec_module(t)

def main():
    t.approved()
    review=json.loads((P/'independent-review.json').read_text())
    command=json.loads((P/'RUN-COMMAND.json').read_text())
    if review.get('parent_sha256')!=hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest():
        raise ValueError('parent differs from independent review')
    if review.get('run_command_sha256')!=hashlib.sha256((P/'RUN-COMMAND.json').read_bytes()).hexdigest():
        raise ValueError('command differs from independent review')
    expected=['/Library/Developer/CommandLineTools/usr/bin/python3','-I','-B',str(P/'transport.py')]
    if command!={'argv':expected,'cwd':str(P),'environment':{'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},'timeout_seconds':20}:
        raise ValueError('unexpected selected process configuration')
    if (P/'parent-intent.json').exists():raise ValueError('parent attempt already exists; no retry')
    def save(name,value):
        payload=(json.dumps(value,sort_keys=True,indent=2)+'\n').encode()
        if len(payload)>8192:raise ValueError('parent receipt cap')
        t.m.budget(len(payload));fd=os.open(P/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'wb') as stream:stream.write(payload);stream.flush();os.fsync(stream.fileno())
        fd=os.open(P,os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
    save('parent-intent.json',{'state':'unknown until terminal','relaunch_allowed':False,'command':command,
                             'independent_review_sha256':hashlib.sha256((P/'independent-review.json').read_bytes()).hexdigest(),
                             'budget':t.m.budget(8192)})
    started=time.monotonic();terminal={'state':'unknown','relaunch_allowed':False}
    try:
        result=subprocess.run(command['argv'],cwd=command['cwd'],env=command['environment'],stdin=subprocess.DEVNULL,
                              capture_output=True,timeout=20)
        terminal.update(state='observed-process-terminal',exit_code=result.returncode,
                        stdout_bytes=len(result.stdout),stderr_bytes=len(result.stderr),
                        stdout_sha256=hashlib.sha256(result.stdout).hexdigest(),stderr_sha256=hashlib.sha256(result.stderr).hexdigest(),
                        child_reaped=True)
        if len(result.stdout)>16384 or len(result.stderr)>4096:raise ValueError('child capture envelope exceeded')
    except subprocess.TimeoutExpired:
        terminal.update(error='child deadline expired; subprocess.run killed and reaped its direct child',child_reaped=True)
    except Exception as error:terminal.update(error_type=type(error).__name__,error=str(error)[:512])
    terminal['elapsed_seconds']=round(time.monotonic()-started,4)
    save('parent-terminal.json',terminal)
    print(json.dumps(terminal,indent=2))
    return 0 if terminal.get('exit_code')==0 and 'error' not in terminal else 1

if __name__=='__main__':raise SystemExit(main())
