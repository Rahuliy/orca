import base64,importlib.util,io,json,os
from pathlib import Path
from unittest.mock import patch
B=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('snapshots',B/'load-snapshots.py');loader=importlib.util.module_from_spec(spec);spec.loader.exec_module(loader);m=loader.load();c=m['core']
CASES=[]
def check(name,fn):fn();CASES.append(dict(name=name,passed=True))
def doc():
    versions={}
    for v in ['1.19.6','2.0.0','2.1.0']:
        versions[v]=dict(name=c.NAME,version=v,types='index.d.ts',typeScriptVersion='5.2',dependencies={'@types/node':'*','@types/connect':'*'},peerDependencies={},dist=dict(tarball='https://registry.npmjs.org/@types/body-parser/-/body-parser-'+v+'.tgz',integrity='sha512-'+base64.b64encode(b'x'*64).decode()))
    return dict(name=c.NAME,versions=versions,**{'dist-tags':{'latest':'2.1.0'}})
class Response:
    def __init__(self,body=None,headers=None,status=200,url=c.URL):self.body=json.dumps(doc()).encode() if body is None else body;self.stream=io.BytesIO(self.body);self.headers={'Content-Type':'application/json',**(headers or {})};self.status=status;self.url=url
    def read(self,n):return self.stream.read(n)
    def __enter__(self):return self
    def __exit__(self,*args):pass
class Opener:
    def __init__(self,response=None,error=None):self.calls=0;self.response=response or Response();self.error=error
    def open(self,req,timeout):
        self.calls+=1;assert req.full_url==c.URL and req.method=='GET' and timeout==10
        assert not any(k.lower() in ('authorization','cookie','proxy-authorization') for k,v in req.header_items())
        if self.error:raise self.error
        return self.response
class MemoryStore:
    source_sha='fake-source';selection_sha='fake-selection'
    def __init__(self,begin_fail=False,finish_fail=False):self.consumed=False;self.failed=False;self.body=None;self.begin_fail=begin_fail;self.finish_fail=finish_fail
    def begin(self,result):
        if self.begin_fail:raise OSError('injected pre-request persistence failure')
    def response(self,body):self.body=body
    def finish(self,result):
        if self.finish_fail:self.failed=True;raise OSError('injected terminal persistence failure')
def run(response=None,store=None,opener=None):
    s=store or MemoryStore();o=opener or Opener(response);return s,o,c.request(s,o)
def positive():
    s,o,result=run();assert result['state']=='publisher-metadata-candidate-only' and result['candidate']['version']=='2.0.0' and o.calls==1 and s.body
    again=c.request(s,o);assert again['state']=='unknown' and o.calls==1
check('one fake response chooses minimum stable declaration major2 instead of latest; replay refuses',positive)
for label,response in [
 ('status',Response(status=404)),('url',Response(url='https://registry.npmjs.org/other')),
 ('encoding',Response(headers={'Content-Encoding':'gzip'})),('type',Response(headers={'Content-Type':'text/plain'})),
 ('declared-overrun',Response(headers={'Content-Length':str(c.CAP+1)})),('bad-length',Response(headers={'Content-Length':'invalid'})),
 ('observed-overrun',Response(body=b'x'*(c.CAP+1))),('truncated',Response(headers={'Content-Length':'99999'})),
 ('json',Response(body=b'not json')),('duplicate-json',Response(body=b'{"name":"x","name":"y"}'))]:
    def refuses(label=label,response=response):
        s,o,result=run(response);assert result['state']=='HOLD' and s.body is None and o.calls==1
        assert c.request(s,o)['state']=='unknown' and o.calls==1
    check('whole fake transport '+label+' holds without body/retry',refuses)
for label,change in [('identity',lambda d:d.update(name='wrong')),('versions',lambda d:d.update(versions=[])),('entry',lambda d:d['versions']['2.0.0'].update(types='other')),('compiler',lambda d:d['versions']['2.0.0'].update(typeScriptVersion='99.0')),('integrity',lambda d:d['versions']['2.0.0']['dist'].update(integrity='sha512-bad')),('tarball',lambda d:d['versions']['2.0.0']['dist'].update(tarball='https://unselected.invalid/x')),('deprecated',lambda d:d['versions']['2.0.0'].update(deprecated='not selected')),('dependencies',lambda d:d['versions']['2.0.0'].update(dependencies=[]))]:
    def refuses(change=change):
        d=doc();change(d);s,o,result=run(Response(json.dumps(d).encode()));assert result['state']=='HOLD' and s.body is None and o.calls==1
    check('candidate '+label+' refuses without switching to another version',refuses)
def preeffect():
    s,o,result=run(store=MemoryStore(begin_fail=True));assert result['state']=='HOLD' and o.calls==0
    s.begin_fail=False;assert c.request(s,o)['state']=='unknown' and o.calls==0
check('missing pre-effect receipt never opens and never rearms',preeffect)
def terminal():
    s,o,result=run(store=MemoryStore(finish_fail=True));assert result['state']=='unknown' and o.calls==1
check('terminal failure preserves consumed unknown',terminal)
def redirect():
    try:c.NoRedirect().redirect_request(None,None,302,'',{},'https://registry.npmjs.org/other');assert False
    except ValueError:pass
check('real reviewed redirect handler refuses',redirect)
def deadline():
    timers=[];s=MemoryStore()
    with patch.object(c,'actual_opener',return_value=Opener()),patch.object(c.signal,'signal'),patch.object(c.signal,'setitimer',side_effect=lambda *args:timers.append(args)):
        result=c.run_actual(s)
    assert result['state']=='publisher-metadata-candidate-only' and [v[1] for v in timers]==[15,0]
check('actual wire envelope uses fixed total deadline without network in test',deadline)
def tls():
    class Bad:check_hostname=False;verify_mode=0
    with patch.object(c.ssl,'create_default_context',return_value=Bad()):
        try:c.actual_opener();assert False
        except ValueError:pass
check('TLS hostname/certificate downgrade refuses before opener',tls)
def filesystem():
    store=m['store'].Store(m['recorder'].P/'metadata-synthetic',dict(invocationId='synthetic-one-metadata'), 'fake-source','fake-selection')
    try:
        o=Opener();result=c.request(store,o);assert result['state']=='publisher-metadata-candidate-only' and o.calls==1
        assert (store.path/'response.json').read_bytes()==o.response.body
        assert c.request(store,o)['state']=='unknown' and o.calls==1
    finally:store.close()
check('real owned publication/response/receipt/readback with fake network',filesystem)
print(json.dumps(dict(cases=CASES,count=len(CASES),scope='No real acquisition; fake opener/response and persistence faults; one real newly owned store filesystem; official HTTPS policy helpers only.')))
