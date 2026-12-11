"""Inactive exact worker controller; process creation must be injected and CLI refuses."""
import hashlib,json,time,subprocess
def run(config,recorder,*,spawn,channels,clock=time.monotonic,guard=lambda:None,expected_binding=None):
    if config.get('id')!='pmg-file-worker-v17':raise ValueError('literal worker case binding required')
    state=dict(handleScope='original Popen object only; numeric PID is telemetry, never signal ownership',state='unknown',go=False,events=[],seen=0,retained=0,exit=None,reaped=False,errors=[],relaunchAllowed=False)
    process=None;pipe=None;buffer=b'';started=clock();streams={'stdout':bytearray(),'stderr':bytearray()}
    def persist():
        if not recorder.update(state):raise OSError('worker receipt unknown')
    try:
        guard();persist()
        process=spawn(config['argv'],cwd=config['cwd'],env=config['environment'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        state['pid']=process.pid;persist();pipe=channels(process)
        while clock()-started<8:
            guard()
            for name,data in pipe.read(0.05):
                if data is None:continue
                state['seen']+=len(data)
                keep=data[:max(0,65536-state['retained'])];streams[name].extend(keep);state['retained']+=len(keep)
                if not recorder.capture(name,keep):raise OSError('worker stream persistence unknown')
                if state['seen']>32768:raise ValueError('selected parent event stream ceiling')
                if name=='stderr' and data:raise ValueError('worker stderr; HOLD')
                if name=='stdout':
                    buffer+=data
                    if b'\n' not in buffer and len(buffer)>4096:raise ValueError('worker line ceiling')
                    while b'\n' in buffer:
                        line,_,buffer=buffer.partition(b'\n')
                        if len(line)>4096:raise ValueError('worker line ceiling')
                        event=json.loads(line)
                        if not isinstance(event,dict):raise ValueError('event must be object')
                        expected_steps=('W05-await-durable-go','W10-before-Worker','W20-online','W30-message','W70-exit')
                        index=len(state['events'])
                        if index>=len(expected_steps) or event.get('step')!=expected_steps[index]:raise ValueError('unexpected/duplicate/out-of-order native step')
                        if index==0 and (not expected_binding or event.get('configSHA256')!=expected_binding or event.get('childPath')!=config['childPath']):raise ValueError('ready source/config identity mismatch')
                        if not state['go'] and event.get('step')!='W05-await-durable-go':raise ValueError('unexpected event before original ready; no GO')
                        if len(state['events'])>=20:raise ValueError('worker event ceiling')
                        state['events'].append(event);persist()
                        if event.get('step')=='W05-await-durable-go':
                            if state['go']:raise ValueError('duplicate ready; no second GO')
                            state['go']=True;state['authorization']='exact original command/source before GO';persist()
                            pending=b'GO\n'
                            while pending:
                                count=process.stdin.write(pending)
                                if not isinstance(count,int) or count<=0 or count>len(pending):raise OSError('unknown/partial GO write')
                                pending=pending[count:]
                            process.stdin.flush();process.stdin.close()
            state['exit']=process.poll()
            if state['exit'] is not None and pipe.closed():break
        state['exit']=process.poll()
        if state['exit'] is None or not pipe.closed():raise TimeoutError('worker controller observation unknown')
        if buffer:raise ValueError('truncated ready/event at EOF')
        process.wait(timeout=0);state['reaped']=True
        end=next((e for e in reversed(state['events']) if e.get('step')=='W70-exit'),None)
        steps=[e.get('step') for e in state['events']]
        ordered=all(s in steps for s in ('W05-await-durable-go','W10-before-Worker','W20-online','W30-message','W70-exit'))
        if ordered:ordered=steps.index('W05-await-durable-go')<steps.index('W10-before-Worker')<steps.index('W20-online')<steps.index('W30-message')<steps.index('W70-exit')
        message=next((e for e in state['events'] if e.get('step')=='W30-message'),{})
        before=next((e for e in state['events'] if e.get('step')=='W10-before-Worker'),{})
        refused=any(s in steps for s in ('W11-constructor-error','W60-error','W61-message-error','W62-unexpected-stream','W80-owned-handle-terminate','W90-observation-deadline'))
        if state['exit']==0 and end and end.get('code')==0 and end.get('success') is True and message.get('matched') is True and before.get('filename')==config['childPath'] and state['go'] and ordered and not refused:state['state']='synthetic-worker-observed'
    except BaseException as error:state['errors'].append(dict(name=type(error).__name__,message=str(error)[:256],errno=getattr(error,'errno',None),code=getattr(error,'code',None),syscall=getattr(error,'syscall',None),path=getattr(error,'filename',None)))
    finally:
        if process is not None:
            try:
                observed=process.poll()
                if observed is not None:
                    state['exit']=observed
                    if not state['reaped']:process.wait(timeout=0);state['reaped']=True
            except BaseException as error:state['errors'].append(dict(name=type(error).__name__,phase='reap',errno=getattr(error,'errno',None),code=getattr(error,'code',None),syscall=getattr(error,'syscall',None),path=getattr(error,'filename',None)));state['state']='unknown'
        if pipe is not None:
            try:pipe.close()
            except BaseException as error:state['errors'].append(dict(name=type(error).__name__,phase='pipe-close'));state['state']='unknown'
        state['elapsed']=clock()-started
        state['streamHashes']={name:hashlib.sha256(value).hexdigest() for name,value in streams.items()}
        try:confirmed=recorder.update(state)
        except BaseException as error:
            confirmed=False;state['errors'].append(dict(name=type(error).__name__,phase='final-receipt'))
        if state['errors'] or not confirmed:state['state']='unknown'
    return state
if __name__=='__main__':raise SystemExit('inactive source-only Worker controller; no native spawn selected')
