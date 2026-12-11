import hashlib,json,os
from pathlib import Path
if 'RECORDER' not in globals() or 'CONTROLLER' not in globals():raise ValueError('verified worker snapshots required')
B=Path(__file__).resolve().parent
def configuration():
    raw=(B/'WORKER-CONFIG.json').read_bytes();config=json.loads(raw)
    reference_path=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v13-2026-12-04/next-primitive-proposal.json')
    reference_bytes=reference_path.read_bytes()
    if hashlib.sha256(reference_bytes).hexdigest()!='15ae82a4ce5dbe9b7caa6f5c108cca1140b10315fe2d1138f28e75c0ccbefe8c':raise ValueError('selected primitive proposal changed')
    reference=json.loads(reference_bytes)
    if config['profile']!=reference['argv'][2] or config['environment']!=reference['environment']:raise ValueError('selected policy/environment changed')
    if config['id']!='pmg-file-worker-v14' or config['argv']!=['/usr/bin/sandbox-exec','-f',config['profile'],'/usr/local/bin/node',str(B/'worker-entry.cjs')]:raise ValueError('fixed worker command required')
    if config['cwd']!='/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action':raise ValueError('fixed worker cwd required')
    for path,digest in config['sourcePins'].items():
        hasher=hashlib.sha256()
        with Path(path).open('rb') as file:
            for value in iter(lambda:file.read(65536),b''):hasher.update(value)
        if hasher.hexdigest()!=digest:raise ValueError('worker input binding mismatch')
    return config,hashlib.sha256(raw).hexdigest()
class WorkerAttempt:
    def __init__(self,path,original_id):
        if not original_id:raise ValueError('original worker attempt identity required')
        self.path=Path(path);self.original_id=original_id;self.consumed=False
    def run(self,*,spawn,channels,clock):
        if self.consumed:return dict(state='unknown',relaunchAllowed=False)
        self.consumed=True;recorder=None
        try:
            config,digest=configuration();RECORDER.resource_guard(176128)
            recorder=RECORDER.Recorder(self.path,dict(invocationId=self.original_id,configurationSHA256=digest))
            result=CONTROLLER.run(config,recorder,spawn=spawn,channels=channels,clock=clock,guard=lambda:RECORDER.resource_guard())
            try:recorder.save('terminal.json',result)
            except BaseException as error:result.update(state='unknown',terminalError=type(error).__name__)
            return result
        except BaseException as error:return dict(state='unknown',relaunchAllowed=False,error=type(error).__name__)
        finally:
            if recorder is not None:recorder.close()
    @staticmethod
    def recover(original_id=None):return dict(state='unknown',originalIdentity=original_id,relaunchAllowed=False)
if __name__=='__main__':raise SystemExit('inactive exact Worker caller; no native execution selected')
