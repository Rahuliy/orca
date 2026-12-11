import json,types,hashlib,base64,io,os
from pathlib import Path
from unittest.mock import patch
B=Path(__file__).resolve().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v19-2026-12-04');cases=[]
def load(n,bindings={}):
 m=types.ModuleType(n);m.__file__=str(B/n);m.__dict__.update(bindings);exec(compile((B/n).read_bytes(),m.__file__,'exec'),m.__dict__);return m
G=load('stage-budget.py');G.guard(655360);C=load('metadata-core.py');PUB=load('directory-publication.py');R=load('durable-recorder.py',dict(PUBLICATION=PUB,STAGE=G));S=load('metadata-store.py',dict(RECORDER=R))
def case(n,f):f();cases.append(dict(name=n,passed=True))
def row(version='3.4.30'):
 return dict(name='@types/connect',version=version,types='index.d.ts',dependencies={'@types/node':'*'},typeScriptVersion='3.8',dist=dict(tarball='https://registry.npmjs.org/@types/connect/-/connect-'+version+'.tgz',integrity='sha512-'+base64.b64encode(b'x'*64).decode()))
def doc():return dict(name='@types/connect',versions={'3.4.30':row(),'3.4.40':row('3.4.40')},**{'dist-tags':{'latest':'3.4.40'}})
class Response:
 status=200;url=C.URL
 def __init__(self,body=None,headers=None,status=200,url=None):self.body=io.BytesIO(json.dumps(doc()).encode() if body is None else body);self.headers={'Content-Type':'application/json','Content-Encoding':'identity'} if headers is None else headers;self.status=status;self.url=C.URL if url is None else url
 def read(self,n):return self.body.read(n)
 def __enter__(self):return self
 def __exit__(self,*args):return False
class Store:
 consumed=False;source_sha='synthetic';selection_sha='synthetic';failed=False
 def __init__(self,fail=None):self.fail=fail;self.steps=[]
 def begin(self,v):self.steps.append('durable-unknown');self.fail_if('begin')
 def response(self,v):self.steps.append('response');self.fail_if('response')
 def finish(self,v):self.steps.append('terminal');self.fail_if('finish')
 def fail_if(self,phase):
  if self.fail==phase:self.failed=True;raise OSError(5,'synthetic '+phase)
class Opener:
 def __init__(self,response,store):self.response=response;self.store=store;self.calls=0
 def open(self,request,timeout):
  assert self.store.steps[0]=='durable-unknown' and request.full_url==C.URL and request.get_method()=='GET' and timeout==10
  assert not any(k.lower() in ['authorization','cookie','proxy-authorization'] for k in request.headers);self.calls+=1;return self.response

def one():
 s=Store();o=Opener(Response(),s);r=C.request(s,o,lambda:0);assert r['state']=='publisher-metadata-candidate-only' and r['candidate']['version']=='3.4.30' and o.calls==1 and s.steps==['durable-unknown','response','terminal'];assert C.request(s,o)['state']=='unknown' and o.calls==1
case('minimum stable publisher-qualified candidate, exact request and immutable consumed store',one)
def reject_response(response):
 s=Store();o=Opener(response,s);r=C.request(s,o,lambda:0);assert r['state']=='HOLD' and o.calls==1 and 'response' not in s.steps
for name,r in [('declared cap',Response(headers={'Content-Type':'application/json','Content-Length':'262145'})),('observed cap',Response(b'x'*262145)),('wrong status',Response(status=302)),('redirect URL',Response(url='https://example.invalid/')),('compressed representation',Response(headers={'Content-Type':'application/json','Content-Encoding':'gzip'})),('truncated length',Response(b'{}',headers={'Content-Type':'application/json','Content-Length':'3'})),('duplicate keys',Response(b'{"name":1,"name":2}')),('wrong package',Response(b'{"name":"other","versions":{}}'))]:case(name+' consumes one fake request and refuses retention',lambda r=r:reject_response(r))
for name,change in [('wrong tarball',lambda x:x['dist'].update(tarball='https://example.invalid/a')),('wrong SRI',lambda x:x['dist'].update(integrity='sha512-eA==')),('unsupported compiler',lambda x:x.update(typeScriptVersion='9.0')),('wrong entry',lambda x:x.update(types='main.js'))]:
 def invalid(change=change):
  d=doc();d['versions']={'3.4.30':row()};change(d['versions']['3.4.30']);reject_response(Response(json.dumps(d).encode()))
 case(name+' does not select a fallback candidate',invalid)
for phase in ('begin','response','finish'):
 def fault(phase=phase):
  s=Store(phase);o=Opener(Response(),s);r=C.request(s,o,lambda:0);assert r['state']=='unknown' and o.calls==(0 if phase=='begin' else 1)
 case(phase+' receipt fault holds unknown and never repeats',fault)
def transport_failure():
 s=Store();o=Opener(Response(),s)
 with patch.object(o,'open',side_effect=TimeoutError('fixed fake socket deadline')):r=C.request(s,o,lambda:0)
 assert r['state']=='HOLD' and r['requests']==1
case('fake timeout consumes original without retry',transport_failure)
def tls():
 context=types.SimpleNamespace(check_hostname=True,verify_mode=C.ssl.CERT_REQUIRED);seen=[]
 with patch.object(C.ssl,'create_default_context',return_value=context),patch.object(C.urllib.request,'build_opener',side_effect=lambda *args:seen.extend(args) or object()):C.actual_opener()
 assert any(isinstance(x,C.urllib.request.ProxyHandler) and x.proxies=={} for x in seen) and any(isinstance(x,C.NoRedirect) for x in seen)
 try:C.NoRedirect().redirect_request(None,None,302,'',{},'https://example.invalid');raise AssertionError('redirect accepted')
 except ValueError:pass
case('actual opener construction uses verified TLS, empty proxy map and rejecting redirect handler, no network',tls)
def alarm():
 calls=[];s=Store()
 with patch.object(C,'actual_opener',return_value=object()),patch.object(C,'request',side_effect=lambda *a:calls.append('fake-only') or {'state':'HOLD'}),patch.object(C.signal,'signal'),patch.object(C.signal,'setitimer',side_effect=lambda *a:calls.append(a)):
  C.run_actual(s)
 assert calls[0]==(C.signal.ITIMER_REAL,15) and calls[-1]==(C.signal.ITIMER_REAL,0) and calls.count('fake-only')==1
case('actual selected total deadline is set and reset with only injected fake request',alarm)
def filesystem():
 path=P/'metadata-synthetic';s=S.Store(path,{'invocationId':'synthetic-only'},'synthetic-source','synthetic-selection');o=Opener(Response(),s)
 original=s.begin
 def begin(v):original(v);s.steps=['durable-unknown']
 s.begin=begin
 try:
  r=C.request(s,o,lambda:0);assert r['state']=='publisher-metadata-candidate-only' and (path/'response.json').exists() and (path/'http-terminal.json').exists()
  try:S.Store(path,{'invocationId':'same-original'},'s','s');raise AssertionError('existing intent replay')
  except FileExistsError:pass
 finally:s.close()
case('real owned recorder/publication/status/response/terminal persistence and original claim replay, fake HTTP only',filesystem)
print(json.dumps(dict(passed=True,count=len(cases),cases=cases,sourceSHA256={n:hashlib.sha256((B/n).read_bytes()).hexdigest() for n in ['metadata-core.py','metadata-store.py','stage-budget.py']},scope='Fake HTTP/clock/error/TLS construction and one real owned synthetic recorder/store; no actual opener.open or request. Real candidate version remains unselected.')))
