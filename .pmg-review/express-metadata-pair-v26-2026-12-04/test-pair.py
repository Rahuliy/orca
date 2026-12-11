"""New selector/store/boundary splices only; all HTTP is fake."""
import base64,copy,hashlib,io,json,os,selectors,subprocess,time,types,unittest.mock
from pathlib import Path
B=Path(__file__).absolute().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v26-2026-12-04');SDK='/Library/Developer/CommandLineTools/usr/bin/python3'
sha=lambda x:hashlib.sha256(x).hexdigest();enc=lambda x:json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def load(n):
 m=types.ModuleType(n);m.__file__=str(B/n);exec(compile((B/n).read_bytes(),str(B/n),'exec'),m.__dict__);return m
entry=load('metadata-ingress.py');select=load('selector.py');budget=load('stage-budget.py');rows=[]
def case(name,fn):budget.guard(32768);fn();rows.append(dict(name=name,passed=True))
def private(p):
 if not p.parent.exists():private(p.parent)
 p.mkdir(mode=0o700);fd=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
def save(p,x):
 data=x if isinstance(x,bytes) else enc(x)+b'\n';budget.guard(len(data));fd=os.open(p,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:
  at=0
  while at<len(data):n=os.write(fd,data[at:]);assert n>0;at+=n
  os.fsync(fd);assert os.pread(fd,len(data)+1,0)==data
 finally:os.close(fd)
 fd=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
def row(key,v):
 p=select.PACKAGES[key];return dict(name=p['name'],version=v,types='index.d.ts',typeScriptVersion='5.6',dependencies={'@types/node':'*','@types/qs' if key=='core' else '@types/send':'*'},peerDependencies={},dist=dict(tarball='https://registry.npmjs.org/@types/'+p['slug']+'/-/'+p['slug']+'-'+v+'.tgz',integrity='sha512-'+base64.b64encode(b'x'*64).decode(),fileCount=5,unpackedSize=12345))
def doc(key):
 low='5.0.0' if key=='core' else '2.0.1';high='5.1.0' if key=='core' else '2.1.0';return dict(name=select.PACKAGES[key]['name'],versions={high:row(key,high),low:row(key,low)},**{'dist-tags':{'latest':high}})
def rejected(body,key,code):
 try:select.select(body,key)
 except select.Hold as e:assert e.code==code,(e.code,code)
 else:raise AssertionError('expected '+code)
for key in ['core','static']:
 def good(key=key):
  d=doc(key);r=select.select(enc(d),key);assert r['version']==('5.0.0' if key=='core' else '2.0.1') and r['compatibilityQualified'] is False and r['archiveRequested'] is False
  d['versions']=dict(reversed(list(d['versions'].items())));assert select.select(enc(d),key)==r
 case(key+'-minimum-in-range-not-latest-not-guessed-bound',good)
 changes=[('package',lambda d,low:d.update(name='@types/wrong'),'PACKAGE_IDENTITY'),('floor',lambda d,low:d['versions'][low].pop('typeScriptVersion'),'COMPILER_FLOOR_MISSING'),('branch',lambda d,low:d['versions'][low].update(typesVersions={'<=5.7':{'*':['ts5.7/*']}}),'UNQUALIFIED_TYPESVERSIONS'),('exports',lambda d,low:d['versions'][low].update(exports={'.':'./other.d.ts'}),'UNQUALIFIED_EXPORTS'),('range',lambda d,low:d['versions'][low]['dependencies'].update({'x':'^1.0.0 || ^2.0.0'}),'RANGE_UNSUPPORTED'),('peer',lambda d,low:d['versions'][low].update(peerDependencies={'unknown-peer':'*'}),'PEER_CONTEXT_MISSING'),('conflict',lambda d,low:d['versions'][low]['dependencies'].update({'@types/node':'^18'}),'PINNED_CONTEXT_CONFLICT'),('entry',lambda d,low:d['versions'][low].update(typings='other.d.ts'),'DECLARATION_ENTRY_AMBIGUOUS'),('url',lambda d,low:d['versions'][low]['dist'].update(tarball='https://other.invalid/input.tgz'),'PUBLISHER_URL'),('sri',lambda d,low:d['versions'][low]['dist'].update(integrity='sha512-eA=='),'PUBLISHER_SRI')]
 for name,change,code in changes:
  def bad(key=key,change=change,code=code):
   d=doc(key);low=min(d['versions'],key=select.version);change(d,low);rejected(enc(d),key,code)
  case(key+'-refuse-'+name,bad)
 case(key+'-duplicate-json',lambda key=key:rejected(b'{"name":"x","name":"y","versions":{}}',key,'DUPLICATE_JSON_KEY'))
 def unsupported(key=key):
  d=doc(key);d['versions']['5.00.0' if key=='core' else '2.00.1']={};rejected(enc(d),key,'VERSION_KEY_UNSUPPORTED')
 case(key+'-noncanonical-version',unsupported)
 def floor_skip(key=key):
  d=doc(key);low=min(d['versions'],key=select.version);d['versions'][low]['typeScriptVersion']='8.0';assert select.select(enc(d),key)['version']==max(d['versions'],key=select.version)
 case(key+'-proven-floor-conflict-excluded',floor_skip)
class Response:
 def __init__(self,body,url,status=200,headers=None):self.body=io.BytesIO(body);self.url=url;self.status=status;self.headers=headers if headers is not None else {'Content-Type':'application/json'}
 def read(self,n):return self.body.read(n)
 def __enter__(self):return self
 def __exit__(self,*a):return False
class FakeOpener:
 def __init__(self,response):self.response=response;self.calls=0
 def open(self,request,timeout):self.calls+=1;assert timeout==10;return self.response
snaps={n:(B/n).read_bytes() for n in entry.SOURCE_NAMES}
for key in ['core','static']:
 root=P/'synthetic-store'/(key+'-normal');private(root);bound=entry.Bundle(root,True,key,snaps,'synthetic-binding');core=bound.load('metadata-core.py');store_type=bound.load('metadata-store.py').Store
 def normal():
  store=store_type(root/('metadata-'+key),dict(originalInvocation=select.PACKAGES[key]['original'],fixtureOnly=True));op=FakeOpener(Response(enc(doc(key)),select.PACKAGES[key]['url']))
  try:
   r=core.request(key,store,op);assert r['state']=='publisher-metadata-candidate-only' and op.calls==1 and json.loads((store.path/'http-terminal.json').read_bytes())==r and (store.path/'response.json').read_bytes()==enc(doc(key))
   assert core.request(key,store,op)['state']=='unknown' and op.calls==1
   before={p.name:sha(p.read_bytes()) for p in store.path.iterdir()}
   try:store_type(store.path,{})
   except FileExistsError:pass
   else:raise AssertionError('store rearmed')
   assert before=={p.name:sha(p.read_bytes()) for p in store.path.iterdir()}
  finally:store.close()
 case(key+'-real-store-fake-http-once-and-no-rearm',normal)
 def capped():
  body=enc(doc(key));full=body+b' '*(262144-len(body));measured,saved=core.consume(Response(full,select.PACKAGES[key]['url']),select.PACKAGES[key]['url']);assert len(saved)==262144 and measured['observedBytes']==262144
  try:core.consume(Response(full+b'x',select.PACKAGES[key]['url']),select.PACKAGES[key]['url'])
  except core.Refusal as e:assert e.code=='OBSERVED_RESPONSE_CAP' and e.measured['observedBytes']==262145
  else:raise AssertionError('cap waived')
 case(key+'-hard-stream-cap-in-memory-only',capped)
 for fault in ['wrong-url','status','declared-cap','encoding','type','short']:
  def http_fault(fault=fault):
   body=enc(doc(key));url=select.PACKAGES[key]['url'];status=200;headers={'Content-Type':'application/json'}
   if fault=='wrong-url':url+='?unexpected'
   if fault=='status':status=302
   if fault=='declared-cap':headers['Content-Length']='262145'
   if fault=='encoding':headers['Content-Encoding']='gzip'
   if fault=='type':headers['Content-Type']='text/plain'
   if fault=='short':headers['Content-Length']=str(len(body)+1)
   try:core.consume(Response(body,url,status,headers),select.PACKAGES[key]['url'])
   except core.Refusal:pass
   else:raise AssertionError('HTTP refusal missed')
  case(key+'-HTTP-'+fault,http_fault)
 for fault in ['response-open','terminal-open','pre-get-fsync']:
  def storage_fault(fault=fault):
   local=P/'synthetic-store'/(key+'-'+fault);private(local);obj=entry.Bundle(local,True,key,snaps,'synthetic-binding');module=obj.load('metadata-store.py');coremod=obj.load('metadata-core.py');store=module.Store(local/('metadata-'+key),dict(originalInvocation=select.PACKAGES[key]['original'],fixtureOnly=True));op=FakeOpener(Response(enc(doc(key)),select.PACKAGES[key]['url']));original_open=module.os.open;original_fsync=module.os.fsync
   def fail_open(path,*a,**kw):
    if Path(path)==store.path/('response.json' if fault=='response-open' else 'http-terminal.json'):raise OSError(5,'synthetic open')
    return original_open(path,*a,**kw)
   def fail_sync(fd):
    if fd==store.slot:raise OSError(5,'synthetic status fsync')
    return original_fsync(fd)
   try:
    patch=unittest.mock.patch.object(module.os,'fsync',side_effect=fail_sync) if fault=='pre-get-fsync' else unittest.mock.patch.object(module.os,'open',side_effect=fail_open)
    with patch:r=coremod.request(key,store,op)
    assert r['state']=='unknown' and op.calls==(0 if fault=='pre-get-fsync' else 1) and store.consumed
    assert coremod.request(key,store,op)['state']=='unknown' and op.calls==(0 if fault=='pre-get-fsync' else 1)
   finally:store.close()
  case(key+'-storage-'+fault,storage_fault)

def sdk_capture(command,source,root,key,caller=True,env=None,label='original'):
 save(root/(label+'-capture-intent.json'),dict(state='unknown',originalInvocation=select.PACKAGES[key]['original'],fixtureOnly=True,relaunchAllowed=False));started=time.monotonic();p=subprocess.Popen(command['callerArgv'] if caller else command['argv'],cwd=source,env=entry.ENV if env is None else env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE);sel=selectors.DefaultSelector();streams={'stdout':bytearray(),'stderr':bytearray()}
 for name,pipe in [('stdout',p.stdout),('stderr',p.stderr)]:os.set_blocking(pipe.fileno(),False);sel.register(pipe,selectors.EVENT_READ,name)
 complete=False
 try:
  while time.monotonic()-started<20:
   for k,_ in sel.select(.05):
    value=os.read(k.fd,4096)
    if not value:sel.unregister(k.fileobj);k.fileobj.close();continue
    if sum(len(x) for x in streams.values())+len(value)>16384:raise ValueError('SDK fixture capture cap')
    streams[k.data].extend(value)
   if p.poll() is not None and not sel.get_map():complete=True;break
  status=p.wait(timeout=0) if p.poll() is not None else None
 finally:
  for k in list(sel.get_map().values()):k.fileobj.close()
  sel.close()
 record=dict(pid=p.pid,exit=status,reaped=status is not None,captureComplete=complete,stdout=bytes(streams['stdout']).decode(),stderr=bytes(streams['stderr']).decode(),seconds=round(time.monotonic()-started,6),signalsSent=0,fixtureOnly=True,remoteRequests=0)
 save(root/(label+'-capture.json'),record);assert complete and status is not None and not record['stderr'],record;return record,json.loads(record['stdout'])
def cli_fixture(key,name,change=None,caller=False):
 root=P/'synthetic-cli'/name;private(root);source=root/'source';private(source)
 save(source/'metadata-ingress.py',(B/'metadata-ingress.py').read_bytes());save(source/'metadata-caller.py',(B/'metadata-caller.py').read_bytes() if caller else b'# bound unused fixture caller identity\n')
 command=entry.expected_command(source,key);cfg=json.loads((P/('CONFIG-'+key+'.json')).read_bytes());cfg['mode']='production' if change=='escape' else 'synthetic';cfg['commandSHA256']=sha(enc(command)+b'\n')
 if change=='helper':cfg['sources']['selector.py']='0'*64
 save(root/('RUN-COMMAND-'+key+'.json'),command);save(root/('CONFIG-'+key+'.json'),cfg)
 review=dict(approved=True,reviewer='synthetic-only',packageKey=key,originalInvocation=select.PACKAGES[key]['original'],entrySHA256=sha((source/'metadata-ingress.py').read_bytes()),callerSHA256=sha((source/'metadata-caller.py').read_bytes()),configSHA256=sha((root/('CONFIG-'+key+'.json')).read_bytes()),commandSHA256=sha((root/('RUN-COMMAND-'+key+'.json')).read_bytes()),sourceMapSHA256=sha(enc(cfg['sources'])),evidence='private fake-only fixture')
 save(root/(key+'-independent-review.json'),review);gate=dict(review,executionSelected=True,selection='synthetic-only',reviewSHA256=sha((root/(key+'-independent-review.json')).read_bytes()))
 if change=='authority':gate['packageKey']='static' if key=='core' else 'core'
 save(root/(key+'-execution-selection.json'),gate)
 if caller:save(root/'fake-response.json',dict(body=base64.b64encode(enc(doc(key))).decode()))
 return root,source,command
for key in ['core','static']:
 def whole(key=key):
  root,source,command=cli_fixture(key,key+'-whole',caller=True);observed,result=sdk_capture(command,source,root,key)
  assert observed['exit']==0 and result['validation']['state']=='verified-original-metadata-result' and result['originalHandleReaped'] and result['captureComplete'] and result['validation']['candidate']['name']==select.PACKAGES[key]['name'],result
  before={str(p):sha(p.read_bytes()) for p in root.iterdir() if p.is_file() and not p.name.endswith('capture.json') and not p.name.endswith('capture-intent.json')};observed,restart=sdk_capture(command,source,root,key,label='restart');assert observed['exit']==1 and restart['state']=='unknown' and all(sha(Path(p).read_bytes())==value for p,value in before.items())
 case(key+'-whole-private-SDK-caller-and-consumed-restart',whole)
for key,change,step,code in [('core','helper','S10-helper-snapshots','HELPER_SNAPSHOT_HASH'),('static','authority','A20-authority','AUTHORITY_BINDING'),('core','escape','C20-config','CONFIG_SCHEMA'),('static','environment','E10-environment','EXACT_ENVIRONMENT')]:
 def negative(key=key,change=change,step=step,code=code):
  root,source,command=cli_fixture(key,key+'-'+change,change=change);env=dict(entry.ENV)
  if change=='environment':env['UNEXPECTED']='synthetic-only'
  observed,r=sdk_capture(command,source,root,key,False,env);assert observed['exit']==1 and r['state']=='HOLD' and r['rejectingStep']==step and r['code']==code and not (root/('metadata-'+key)).exists(),r
  envelope=json.loads((root/(key+'-ingress.status.bin')).read_bytes().split(b'\n',1)[0]);assert sha(envelope['payload'].encode())==envelope['sha256'] and json.loads(envelope['payload'])==dict(r,step='Z10-terminal')
 case(key+'-literal-ingress-'+change,negative)
record=dict(passed=len(rows),cases=rows,sourceHashes={p.name:sha(p.read_bytes()) for p in B.iterdir() if p.is_file()},scope='Generated metadata; fake HTTP; real owned filesystem/SDK private CLI, original handle capture; injected storage faults; no real HTTP/native compiler',futurePathsAbsent=all(not os.path.lexists(P/n) for key in ['core','static'] for n in [key+'-independent-review.json',key+'-execution-selection.json',key+'-caller.intent.json',key+'-ingress.intent.json','metadata-'+key,'metadata-'+key+'.intent.json']),resources=budget.guard())
save(P/'TEST-RESULTS.json',record);print(json.dumps(dict(passed=len(rows),futurePathsAbsent=record['futurePathsAbsent'],resources=budget.guard())))
