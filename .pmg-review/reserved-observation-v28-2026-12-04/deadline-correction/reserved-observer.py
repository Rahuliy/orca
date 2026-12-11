"""Inactive original-handle observation seam; only injected adapters are accepted."""
import hashlib,re,subprocess
def fields(error,step):
 diagnostic=getattr(error,'diagnostic',None)
 if isinstance(diagnostic,dict):
  fixed={key:value if isinstance(value,str) and re.fullmatch('[A-Za-z0-9_.-]{1,64}',value) else None for key,value in ((key,diagnostic.get(key)) for key in ['code','step'])}
  value=diagnostic.get('pathSHA256');fixed['pathSHA256']=value if isinstance(value,str) and re.fullmatch('[0-9a-f]{64}',value) else None
  value=diagnostic.get('inventoryEntries');fixed['inventoryEntries']=value if type(value) is int and 0<=value<=10000 else None
  return dict(step=step,diagnostic=fixed)
 return dict(step=step,type=type(error).__name__[:48],errno=getattr(error,'errno',None) if isinstance(getattr(error,'errno',None),int) else None)
def observe(store,*,launch,pipes,clock,pause,monitor,argv,cwd,environment):
 result=dict(state='unknown',effectDisposition='HOLD',monitorAdmission=True,monitorFailure=None,exit=None,exitAuthoritative=False,originalHandleReaped=False,captureComplete=False,seenBytes=0,signalsSent=0,relaunchAllowed=False,errors=[],persistenceConfirmed=True)
 streams={'stdout':bytearray(),'stderr':bytearray()};process=None;channel=None;started=clock();step='M10-prelaunch';storage_failed=False;observation_failed=False
 if store.used or not store.ready or store.failed:
  result['errors']=[dict(step='M00-original-claim',code='ORIGINAL_UNAVAILABLE')]
  return result,streams
 store.used=True
 def error(value,where):
  if len(result['errors'])<8:result['errors'].append(fields(value,where))
 def save():
  nonlocal storage_failed
  if storage_failed:return
  try:store.record(result)
  except BaseException as value:storage_failed=True;result['persistenceConfirmed']=False;error(value,'S20-status')
 def check(where):
  if not result['monitorAdmission']:return
  try:monitor()
  except BaseException as value:result.update(monitorAdmission=False,monitorFailure=fields(value,where),effectDisposition='HOLD');save()
 try:
  check(step);save()
  if not result['monitorAdmission'] or storage_failed:return result,streams
  step='M15-prelaunch-deadline'
  if clock()-started>=20:
   result.update(monitorAdmission=False,admissionFailure=dict(step=step,code='OBSERVATION_WINDOW_EXPIRED'))
   return result,streams
  step='P10-original-launch';process=launch(argv,cwd=cwd,env=environment,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE);result['ownedHandleObtained']=True;save();check('M20-after-launch')
  step='P15-pipes-setup';channel=pipes(process)
  while clock()-started<20:
   if channel is not None:
    try:
     for name,value in channel.read(.05):
      if name not in streams:raise ValueError('STREAM_NAME')
      if not value:continue
      result['seenBytes']+=len(value)
      if result['seenBytes']>16384:raise OverflowError('COMBINED_CAPTURE_CUTOFF')
      streams[name].extend(value)
      if not storage_failed:
       try:store.capture(name,value)
       except BaseException as value:storage_failed=True;result['persistenceConfirmed']=False;error(value,'S10-capture')
     save();check('M30-after-output')
    except BaseException as value:observation_failed=True;error(value,'P20-pipes');break
   else:pause(.05)
   step='P30-original-poll';result['exit']=process.poll();save();check('M40-after-poll')
   if result['exit'] is not None and channel is not None and channel.closed():result['captureComplete']=True;break
   check('M50-observation')
  if not result['captureComplete']:observation_failed=True;error(TimeoutError(),'P40-deadline-or-incomplete')
 except BaseException as value:observation_failed=True;error(value,step)
 finally:
  if process is not None:
   try:
    status=process.poll()
    if status is not None:result.update(exit=process.wait(timeout=0),exitAuthoritative=True,originalHandleReaped=True)
   except BaseException as value:observation_failed=True;error(value,'P50-original-owned-wait')
  if channel is not None:
   try:channel.close()
   except BaseException as value:observation_failed=True;error(value,'P60-pipes-close')
  result.update(elapsedSeconds=round(clock()-started,6),stdoutBytes=len(streams['stdout']),stderrBytes=len(streams['stderr']),stdoutSHA256=hashlib.sha256(streams['stdout']).hexdigest(),stderrSHA256=hashlib.sha256(streams['stderr']).hexdigest())
  complete=result['exitAuthoritative'] and result['originalHandleReaped'] and result['captureComplete'] and not observation_failed and not storage_failed and not store.failed
  result.update(step='P70-owned-observation-terminal',state='unknown')
  save()
  if complete and not storage_failed and not store.failed:result['state']='original-completion-recorded'
  if storage_failed or store.failed:result.update(state='unknown',effectDisposition='HOLD',persistenceConfirmed=False)
 return result,streams
def main():raise SystemExit('INACTIVE: no real launch adapter, command, original, gate or native execution is selected')
if __name__=='__main__':main()
