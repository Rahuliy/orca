"""One selected offline API interpretation; no transport or native adapter."""
import hashlib,json,os,signal,stat,sys,types
from pathlib import Path
B=Path(__file__).resolve().parent
P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v17-2026-12-04')
SDK='/Library/Developer/CommandLineTools/usr/bin/python3'
def read(path,cap):
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  s=os.fstat(fd);assert stat.S_ISREG(s.st_mode) and s.st_size<=cap
  data=b''
  while True:
   part=os.read(fd,min(65536,cap+1-len(data)))
   if not part:break
   data+=part
   if len(data)>cap:raise ValueError('input cap')
  key=lambda v:(v.st_dev,v.st_ino,v.st_size,v.st_mtime_ns)
  current=Path(path).lstat()
  if not stat.S_ISREG(current.st_mode) or key(s)!=key(os.fstat(fd)) or key(s)!=key(current) or len(data)!=s.st_size:raise ValueError('input changed')
  return data
 finally:os.close(fd)
def sha(v):return hashlib.sha256(v).hexdigest()
def load(reader=read):
 c=json.loads(reader(B/'API-COMMAND.json',8192))
 if c['selection']!='msg_ebe1cf8ddf5b' or c['argv']!=[SDK,'-I','-B',str(B/'api-loader.py')] or c['cwd']!=str(B) or c['environment']!={'PATH':'/usr/bin:/bin','LANG':'C'} or c['output']!=str(P/'actual-api-interpretation'):raise ValueError('literal selected command required')
 if c['loaderSHA256']!=sha(reader(B/'api-loader.py',16384)):raise ValueError('loader changed')
 if c['input']!={'path':'/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action/.pmg-review/body-parser-archive-v15-2026-12-04/actual-inspection/verified-input.tgz','device':16777233,'inode':185850112,'bytes':3385,'sha256':'689567e54f2c09c2b3128c25a726b7e23c3fe54d94aa178a296ddf6ea1c68d20','sri':'sha512-2xqOfKcCjEVvPzOqRa3Db4+CzY45+urO0ib+EvtV5G8z2SRhjVsEI8C6fXZjd0gLEszk27Z3UTpSgTI5Nh5QTg=='}:raise ValueError('literal input required')
 names={'closed-prefix.py','strict-policy.py','composition.py','declaration-observation.py','stage-budget.py'}
 if set(c['sourcePins'])!=names:raise ValueError('exact whole graph')
 snapshots={n:reader(B/n,65536) for n in names}
 if any(sha(v)!=c['sourcePins'][n] for n,v in snapshots.items()):raise ValueError('helper identity')
 runtime_bytes=reader(B/'API-RUNTIME-PINS.json',8192)
 if sha(runtime_bytes)!='70f7ff66272eb2feefd824af9a27af937ab6f91baaadde5765eb82069c2af265':raise ValueError('runtime catalog changed')
 for pin in json.loads(runtime_bytes).values():
  path=Path(pin['path']).resolve(strict=True)
  if str(path)!=pin['realPath']:raise ValueError('physical path')
  fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
  try:
   s=os.fstat(fd);assert stat.S_ISREG(s.st_mode) and (s.st_dev,s.st_ino,s.st_size)==(pin['device'],pin['inode'],pin['bytes']);h=hashlib.sha256();count=0
   while True:
    v=os.read(fd,65536)
    if not v:break
    h.update(v);count+=len(v)
    if count>s.st_size:raise ValueError('runtime grew')
   if count!=s.st_size or os.fstat(fd).st_mtime_ns!=s.st_mtime_ns or h.hexdigest()!=pin['sha256']:raise ValueError('runtime bytes')
  finally:os.close(fd)
 def module(n,bindings={}):
  m=types.ModuleType(n);m.__file__=str(B/n);m.__dict__.update(bindings);exec(compile(snapshots[n],m.__file__,'exec'),m.__dict__);return m
 g=module('stage-budget.py');prefix=module('closed-prefix.py');observer=module('declaration-observation.py');policy=module('strict-policy.py',dict(PREFIX=prefix,OBSERVER=observer));m=module('composition.py',dict(POLICY=policy,BUDGET=g,COMPOSITION_ID=sha(json.dumps(c['sourcePins'],sort_keys=True).encode())))
 return c,m

def main():
 if sys.argv[1:]:raise ValueError('no read parameters')
 c,m=load();m.budget(524288)
 if os.path.lexists(c['output']):raise ValueError('consumed/unknown; never relaunch')
 for path in (P,P.parent):
  fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY)
  try:
   s=os.fstat(fd)
   if path==P and (s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o700):raise ValueError('owned private output ancestry')
   os.fsync(fd)
  finally:os.close(fd)
 store=m.Store(c['output']);source=m.FileInput(c['input']['path'],{k:v for k,v in c['input'].items() if k!='path'})
 def expired(*args):raise TimeoutError('selected 15-second offline interpretation')
 signal.signal(signal.SIGALRM,expired);signal.setitimer(signal.ITIMER_REAL,15)
 try:r=m.inspect(source,store)
 finally:signal.setitimer(signal.ITIMER_REAL,0)
 r['invocation_id']=c['invocation_id'];data=json.dumps(r)
 if len(data.encode())>32768:print(json.dumps(dict(state='unknown',relaunch_allowed=False,reason='caller output cap')));return 1
 print(data);return 0 if m.success(r) else 1
if __name__=='__main__':raise SystemExit(main())
