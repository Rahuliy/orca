"""Original SDK caller capture; no PID/group signals and no restart authority."""
import json,hashlib
from pathlib import Path
class OuterAttempt:
 def __init__(self,path,invocation):self.path=Path(path);self.invocation=invocation;self.consumed=False
 def run(self,*,launch,pipes,clock):
  if self.consumed:return dict(state='unknown',relaunchAllowed=False)
  self.consumed=True;recorder=None;result=dict(state='unknown',relaunchAllowed=False)
  try:
   recorder=RECORDER.Recorder(self.path,dict(invocationId=self.invocation,configurationSHA256=CONFIG_SHA256,layer='outer',deadlineSeconds=20))
   command=dict(supervisorArgv=CONFIG['innerArgv'],cwd=CONFIG['cwd'],supervisorEnvironment=CONFIG['callerEnvironment'])
   capture,streams=RECORDER.capture(command,recorder,launch=launch,pipes=pipes,now=clock,guard=RECORDER.resource_guard)
   result=dict(**capture,invocationId=self.invocation,configurationSHA256=CONFIG_SHA256)
   if capture['state']=='captured-direct-exit' and capture['observedExit']==0:
    inner=json.loads(bytes(streams['stdout']).decode('utf-8'))
    terminal=RECORDER.regular_read(Path(CONFIG['prospectiveCallerOutput'])/'terminal.json',4096)
    expected=json.loads(terminal)
    if (inner.get('invocationId')==self.invocation and inner.get('configurationSHA256')==CONFIG_SHA256
        and inner.get('terminalSHA256')==hashlib.sha256(terminal).hexdigest()
        and expected.get('state')=='synthetic-worker-observed' and expected.get('invocationId')==self.invocation
        and expected.get('configurationSHA256')==CONFIG_SHA256 and expected.get('reaped') is True):
     result['state']='original-caller-and-worker-observed';result['innerTerminalSHA256']=inner['terminalSHA256']
    else:result['state']='unknown'
   else:result['state']='unknown'
   recorder.save('terminal.json',result)
   if recorder.failed:result['state']='unknown'
   return result
  except BaseException as error:
   result.update(state='unknown',error=RECORDER.error_fields(error,'outer-capture-or-receipt'),relaunchAllowed=False);return result
  finally:
   if recorder is not None:recorder.close()
 @staticmethod
 def recover(*args,**kwargs):return dict(state='unknown',relaunchAllowed=False,reason='No original confirmed caller stream/exit; file visibility cannot authorize a new attempt')
