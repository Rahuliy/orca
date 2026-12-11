from pathlib import Path
import types,json,hashlib
B=Path(__file__).resolve().parent;source=(B/'test-real-caller.py').read_text();prefix=source[:source.index("check('real exclusive")];prefix=prefix.replace("root.mkdir(mode=0o700);cases=[]","cases=[]").replace("E.guard(65536,True)","E.guard(8192,True)");m=types.ModuleType('fixture');m.__file__=str(B/'test-real-caller.py');exec(compile(prefix,str(B/'test-real-caller.py'),'exec'),m.__dict__);cases=[]
for phase in ['original-Popen','observed-before-validation']:
 class Failure(m.FakeRecorder):
  def record(self,value):
   super().record(value)
   if value['phase']==phase:self.failed=True;raise OSError(5,'synthetic persistence')
 r,streams,p,c,rec=m.run(rec=Failure());assert r['state']=='unknown' and p.waits==1 and r['exitAuthoritative'] and r['originalHandleReaped'] and r['exit']==1 and c==[1]
 if phase=='observed-before-validation':assert r['captureComplete'] and streams['stdout'] and r['observationPersistenceError']
 cases.append(dict(phase=phase,passed=True,exitRetained=r['exit'],originalWaitRetained=True))
print(json.dumps(dict(passed=True,count=2,cases=cases,callerSHA256=hashlib.sha256((B/'real-caller.py').read_bytes()).hexdigest(),scope='Final-status and post-Popen persistence errors with fake owned process/clock/recorder only; observed exit/reap/streams are not discarded; no production entry or SDK child.')))
