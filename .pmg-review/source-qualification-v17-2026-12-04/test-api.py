import hashlib,importlib.util,json,os,gzip,types
from pathlib import Path
B=Path(__file__).resolve().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v17-2026-12-04')
def load(name,bindings={}):
 x=types.ModuleType(name);x.__file__=str(B/name);x.__dict__.update(bindings);exec(compile((B/name).read_bytes(),x.__file__,'exec'),x.__dict__);return x
O=load('declaration-observation.py');G=load('stage-budget.py');G.guard(655360);cases=[]
def check(name,fn):fn();cases.append(dict(name=name,passed=True))
def observe(text):
 b=text.encode();return O.observe(b,'synthetic/index.d.ts',hashlib.sha256(b).hexdigest())
def members(form='method'):
 return '\n'.join((key+'(options?: Options): NextHandleFunction;' if form=='method' else key+': (options?: Options) => NextHandleFunction;') for key in O.API)
def positive(text):
 v=observe(text);assert v['complete_requested_api'],v;assert {x['name'] for x in v['actual_declaration_observations']}==set(O.API)
 for x in v['actual_declaration_observations']:
  raw=text.encode()[x['start_byte']:x['end_byte']];assert hashlib.sha256(raw).hexdigest()==x['excerpt_sha256'] and raw.decode()==x['statement']
 return v
check('exported variable links only selected namespace interface',lambda:positive('declare var bp: bp.BodyParser;\ndeclare namespace bp {interface BodyParser {'+members()+'} interface Other {json(): Wrong;}} export = bp;'))
check('callable properties link through exported const and top interface',lambda:positive('interface API {'+members('property')+'} declare const bp: API; export = bp;'))
check('callable interface signature does not hide four methods',lambda:positive('declare var bp: bp.BodyParser; namespace bp {interface BodyParser {(o?: Options): NextHandleFunction;'+members()+'}} export = bp;'))
check('namespace function members with exported assignment',lambda:positive('declare namespace bp {'+' '.join('export function '+x+'(o?: Options): Handler;' for x in O.API)+'} export = bp;'))
check('standalone exported functions and overloads retain linkage',lambda:positive(' '.join('export declare function '+x+'(o: A): H; export declare function '+x+'(o: B): H;' for x in O.API)))
def exclusion():
 source='/* export function json(): Fake; */ const example = `export function raw(): Fake;`; declare var bp: bp.API; namespace bp {interface API {'+members()+'} namespace Nested {function json(): Wrong;}} export = bp;'
 v=positive(source);assert len(v['actual_declaration_observations'])==4 and all('Wrong' not in x['statement'] and 'Fake' not in x['statement'] for x in v['actual_declaration_observations'])
check('comments strings templates and unrelated nested member excluded',exclusion)
def negative(text):assert not observe(text)['complete_requested_api']
for name,text in [('wrong exported type','namespace bp {interface API {'+members()+'}} declare var bp: Wrong; export = bp;'),('same-name unrelated nested members','namespace bp {interface API {nested: Other;} interface Other {'+members()+'}} declare var bp: bp.API; export = bp;'),('unsupported inherited interface','interface API extends Other {} interface Other {'+members()+'} declare var bp: API; export = bp;'),('ambiguous exported assignment','namespace a {'+members()+'} export = a; export = b;'),('generic alias is unknown','type API<T> = T; declare var bp: API<Other>; export = bp;'),('comment example alone is unknown','/* interface API {'+members()+'} export = bp; */'),('literal example alone is unknown','const example = "export function json(): H;";')]:check(name,lambda t=text:negative(t))
def provenance():
 text='// π\nimport { NextHandleFunction } from "connect";\nimport * as http from "http";\ninterface API {'+members()+'} declare const bp: API; export = bp;';v=positive(text);assert [x['modules'] for x in v['observed_import_reference_edges']]==[['connect'],['http']]
check('byte line hash provenance and real import edges',provenance)
PREFIX=load('closed-prefix.py');POLICY=load('strict-policy.py',dict(PREFIX=PREFIX,OBSERVER=O));M=load('composition.py',dict(POLICY=POLICY,BUDGET=G,COMPOSITION_ID='synthetic-v17'))
def tar_entry(name,data):
 h=bytearray(512);h[:len(name)]=name.encode();h[100:108]=b'0000644\0';h[124:136]=('%011o\0'%len(data)).encode();h[148:156]=b'        ';h[156]=48;h[257:265]=b'ustar\x0000';h[148:156]=('%06o\0 '%sum(h)).encode();return bytes(h)+data+b'\0'*((-len(data))%512)
text='import { NextHandleFunction } from "connect"; interface API {'+members()+'} declare const bp: API; export = bp;'
raw=tar_entry('body-parser/index.d.ts',text.encode())+tar_entry('body-parser/package.json',b'{"name":"@types/body-parser","version":"2.2.0","types":"index.d.ts"}')+b'\0'*1024;blob=gzip.compress(raw)
class Input:
 contract=dict(device=1,inode=2,bytes=len(blob),sha256=M.sha(blob),sri=M.sri(blob))
 def read(self):return blob,dict(device=1,inode=2,bytes=len(blob))
root=P/'synthetic-api';root.mkdir(mode=0o700)
def composed():
 s=M.Store(root/'complete');r=M.inspect(Input(),s);assert M.success(r) and r['metadata']['declarations'][0]['complete_requested_api'];assert not M.success(M.inspect(Input(),M.Store(root/'complete')))
check('whole strict parser real receipt and restart unknown no second parse',composed)
def metadata_bound():
 s=M.Store(root/'metadata-over-four-k');value={'data':'x'*5000};s.write('metadata.json',value);assert s.read('metadata.json')[0]==value
check('metadata immediate readback preserves selected sixteen-k ceiling',metadata_bound)
for suffix in ('open','write','fsync','directory-fsync','readback'):
 def failure(suffix=suffix):
  s=M.Store(root/('fault-'+suffix),['metadata.json:'+suffix]);r=M.inspect(Input(),s);assert not M.success(r) and r['recovery']['state']=='unknown'
 check('whole composition metadata '+suffix+' fault remains unknown',failure)
check('terminal persistence failure cannot pass',lambda: (lambda r: (_ for _ in ()).throw(AssertionError()) if M.success(r) else None)(M.inspect(Input(),M.Store(root/'terminal-fault',['terminal.json:fsync']))))
print(json.dumps(dict(passed=True,count=len(cases),cases=cases,sourceSHA256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [B/'declaration-observation.py',B/'composition.py',B/'strict-policy.py']},scope='Generated declaration/archive fixtures only, actual bounded lexical linkage and strict parser/owned receipt storage, synthetic input identity; no retained archive read or native adapter')))
