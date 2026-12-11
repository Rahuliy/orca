"""Standard-library exact-review loader for one credentialless connect metadata response."""
import hashlib,json,os,stat,types,sys
from pathlib import Path
B=Path(__file__).resolve().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v19-2026-12-04')
def sha(v):return hashlib.sha256(v).hexdigest()
def read(path,cap=65536):
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  before=os.fstat(fd)
  if not stat.S_ISREG(before.st_mode) or before.st_size>cap:raise ValueError('regular bounded input')
  value=b''
  while True:
   part=os.read(fd,min(65536,cap+1-len(value)))
   if not part:break
   value+=part
   if len(value)>cap:raise ValueError('input ceiling')
  current=Path(path).lstat();key=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
  if not stat.S_ISREG(current.st_mode) or key(before)!=key(os.fstat(fd)) or key(before)!=key(current) or len(value)!=before.st_size:raise ValueError('input changed')
  return value
 finally:os.close(fd)
def load(reader=read):
 raw=reader(B/'METADATA-COMMAND.json',16384);command=json.loads(raw);review=json.loads(reader(B/'metadata-independent-review.json',8192))
 if review.get('approved') is not True or review.get('reviewer') in (None,'','orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24') or review.get('commandSHA256')!=sha(raw) or review.get('sourcePins')!=command['sourcePins'] or review.get('loaderSHA256')!=sha(reader(B/'metadata-bootstrap.py')) or review.get('originalInvocation')!=command['invocationId']:raise ValueError('independent exact-source metadata review required')
 if command['url']!='https://registry.npmjs.org/@types%2Fconnect' or command['method']!='GET' or command['cap']!=262144 or command['selection']!='msg_1bdbf7666a64' or command['argv']!=['/Library/Developer/CommandLineTools/usr/bin/python3','-I','-B',str(B/'metadata-bootstrap.py')] or command['cwd']!=str(B) or command['environment']!={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'} or command['output']!=str(P/'metadata-actual'):raise ValueError('literal selected invocation required')
 if command['loaderSHA256']!=sha(reader(B/'metadata-bootstrap.py')):raise ValueError('loader identity')
 names={'stage-budget.py','directory-publication.py','durable-recorder.py','metadata-core.py','metadata-store.py'}
 if set(command['sourcePins'])!=names:raise ValueError('exact helper graph')
 snapshots={n:reader(B/n) for n in names}
 if any(sha(v)!=command['sourcePins'][n] for n,v in snapshots.items()):raise ValueError('unverified snapshot')
 for pin in command['physicalInputs']:
  path=Path(pin['path']).resolve(strict=True);s=path.lstat()
  if str(path)!=pin['realPath'] or not stat.S_ISREG(s.st_mode) or (s.st_dev,s.st_ino,s.st_size)!=(pin['device'],pin['inode'],pin['bytes']):raise ValueError('runtime/CA physical identity')
  fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW);h=hashlib.sha256();count=0
  try:
   while True:
    v=os.read(fd,65536)
    if not v:break
    h.update(v);count+=len(v)
    if count>s.st_size:raise ValueError('physical input grew')
   if count!=s.st_size or os.fstat(fd).st_mtime_ns!=s.st_mtime_ns or h.hexdigest()!=pin['sha256']:raise ValueError('runtime/CA content')
  finally:os.close(fd)
 for path,want in command['evidencePins'].items():
  if sha(reader(Path(path),1048576))!=want:raise ValueError('selected local evidence changed')
 def module(n,bindings={}):
  m=types.ModuleType(n);m.__file__=str(B/n);m.__dict__.update(bindings);exec(compile(snapshots[n],m.__file__,'exec'),m.__dict__);return m
 budget=module('stage-budget.py');publication=module('directory-publication.py');recorder=module('durable-recorder.py',dict(PUBLICATION=publication,STAGE=budget));core=module('metadata-core.py');store=module('metadata-store.py',dict(RECORDER=recorder));return command,dict(budget=budget,core=core,store=store,recorder=recorder)
def main():
 if sys.argv[1:]:raise ValueError('no metadata parameters supported')
 command,m=load()
 if dict(os.environ)!=command['environment'] or os.getcwd()!=command['cwd']:raise ValueError('exact caller environment/cwd required')
 if os.path.lexists(command['output']) or os.path.lexists(command['output']+'.intent.json'):raise ValueError('consumed or unknown request; no relaunch')
 m['budget'].guard(524288)
 intent=dict(invocationId=command['invocationId'],selection='msg_1bdbf7666a64',commandSHA256=sha(read(B/'METADATA-COMMAND.json')),url=command['url'],method='GET',cap=262144,relaunchAllowed=False)
 store=m['store'].Store(command['output'],intent,command['sourcePins']['metadata-core.py'],sha(read(B/'METADATA-COMMAND.json')))
 try:result=m['core'].run_actual(store)
 finally:store.close()
 payload=json.dumps(result)
 if len(payload.encode())>8192:print(json.dumps(dict(state='unknown',relaunchAllowed=False,reason='bounded caller output')));return 1
 print(payload);return 0 if result.get('state')=='publisher-metadata-candidate-only' else 1
if __name__=='__main__':
 try:raise SystemExit(main())
 except (OSError,ValueError,KeyError,TypeError) as error:
  print(json.dumps(dict(state='unknown',phase='metadata-bootstrap',errorType=type(error).__name__,errno=getattr(error,'errno',None),relaunchAllowed=False)));raise SystemExit(1)
