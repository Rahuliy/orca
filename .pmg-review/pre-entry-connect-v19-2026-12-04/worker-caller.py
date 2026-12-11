import hashlib,json
from pathlib import Path
if any(name not in globals() for name in ('RECORDER','CONTROLLER','CONFIG','CONFIG_SHA256')):
    raise ValueError('verified whole graph required')
def native_spawn(argv,**kwargs):
    # Source only: this adapter has no callable actual CLI in this stage.
    if argv!=CONFIG['argv'] or kwargs.get('env')!=CONFIG['environment'] or kwargs.get('cwd')!=CONFIG['cwd']:raise ValueError('literal native adapter binding required')
    return RECORDER.subprocess.Popen(argv,**kwargs)
def native_pipes(process):return RECORDER.Pipes(process)
class WorkerAttempt:
    def __init__(self,path,original_id):
        if not original_id:raise ValueError('original identity required')
        self.path=Path(path);self.original_id=original_id;self.consumed=False
    def run(self,*,spawn,pipes,clock):
        if self.consumed:return dict(state='unknown',relaunchAllowed=False)
        self.consumed=True;recorder=None
        try:
            recorder=RECORDER.Recorder(self.path,dict(invocationId=self.original_id,configurationSHA256=CONFIG_SHA256))
            result=CONTROLLER.run(CONFIG,recorder,spawn=spawn,channels=pipes,clock=clock,guard=lambda:RECORDER.resource_guard(),expected_binding=CONFIG_SHA256)
            result.update(invocationId=self.original_id,configurationSHA256=CONFIG_SHA256)
            try:
                recorder.save('terminal.json',result)
                result['terminalSHA256']=hashlib.sha256(RECORDER.regular_read(self.path/'terminal.json',4096)).hexdigest()
            except BaseException as error:result.update(state='unknown',terminalError=type(error).__name__)
            return result
        except BaseException as error:return dict(state='unknown',relaunchAllowed=False,error=type(error).__name__,errno=getattr(error,'errno',None))
        finally:
            if recorder is not None:recorder.close()
    @staticmethod
    def recover(original_id=None):return dict(state='unknown',originalIdentity=original_id,relaunchAllowed=False)
if __name__=='__main__':raise SystemExit('inactive caller; no native executor selection')
