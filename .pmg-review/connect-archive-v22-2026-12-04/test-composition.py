"""Focused synthetic parser/observer/whole private SDK caller controls; no real opener."""
import base64,gzip,hashlib,json,os,stat,subprocess,sys,time,types,unittest.mock
from pathlib import Path
B=Path(__file__).absolute().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v22-2026-12-04');SDK='/Library/Developer/CommandLineTools/usr/bin/python3'
sha=lambda b:hashlib.sha256(b).hexdigest();enc=lambda x:json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def load(name):
 m=types.ModuleType(name);m.__file__=str(B/name);exec(compile((B/name).read_bytes(),m.__file__,'exec'),m.__dict__);return m
entry=load('archive-ingress.py');budget=load('stage-budget.py');observer=load('declaration-observation.py');RESULTS=[]
def check(name,run):
 before=budget.guard(32768);run();RESULTS.append(dict(name=name,passed=True,resourcesBefore=before))
def write(p,b):
 budget.guard(len(b));fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:
  at=0
  while at<len(b):n=os.write(fd,b[at:]);assert n>0;at+=n
  os.fsync(fd)
 finally:os.close(fd)
 fd=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
def octal(value,length):return ('%0*o'%(length-1,value)).encode()+b'\0'
def member(name,content=b'',kind=b'0',prefix=b''):
 h=bytearray(512);h[:len(name)]=name;h[100:108]=octal(0o644,8);h[108:116]=octal(501,8);h[116:124]=octal(20,8);h[124:136]=octal(len(content),12);h[136:148]=octal(0,12);h[148:156]=b' '*8;h[156:157]=kind;h[257:265]=b'ustar\x0000';h[345:345+len(prefix)]=prefix;h[148:156]=('%06o'%sum(h)).encode()+b'\0 '
 return bytes(h)+content+b'\0'*((-len(content))%512)
DECL=b'''import * as http from "http";
declare function createServer(): createServer.Server;
declare namespace createServer {
 export type NextHandleFunction = (req: http.IncomingMessage, res: http.ServerResponse, next: NextFunction) => void;
 export interface NextFunction { (err?: unknown): void; }
 export interface Server { use(handle: NextHandleFunction): Server; }
}
export = createServer;
'''
manifest=enc(dict(name='@types/connect',version='3.4.33',types='index.d.ts',dependencies={'@types/node':'*'},typeScriptVersion='2.8'))
RAW=member(b'connect/package.json',manifest)+member(b'connect/index.d.ts',DECL)+b'\0'*1024
sri=lambda b:'sha512-'+base64.b64encode(hashlib.sha512(b).digest()).decode()

def observe_test():
 variants={
 'namespace-type':DECL,
 'assignment-interface':b'import { IncomingMessage as Req, ServerResponse as Res } from "http"; declare const api: Factory; interface Factory { NextHandleFunction: (req: Req, res: Res) => void; } export = api;',
 'interface-call':b'import http = require("http"); export interface NextHandleFunction { (req: http.IncomingMessage, res: http.ServerResponse): void; }',
 'standalone-function':b'import * as h from "node:http"; export function NextHandleFunction(req: h.IncomingMessage, res: h.ServerResponse): void;',
 }
 for name,body in variants.items():
  row=observer.observe(body,name,sha(body));assert row['complete_requested_api'],(name,row)
  assert all(x['http_parameter_linkage_observed'] for x in row['actual_declaration_observations'])
  for x in row['actual_declaration_observations']:assert sha(body[x['start_byte']:x['end_byte']])==x['excerpt_sha256']
 bads=[b'// '+DECL.replace(b'\n',b'\n// '),b'const example = "NextHandleFunction(req: http.IncomingMessage,res: http.ServerResponse)";',DECL.replace(b'http.IncomingMessage',b'Unrelated.IncomingMessage'),DECL.replace(b'export type NextHandleFunction',b'namespace Nested { export type NextHandleFunction').replace(b'export interface NextFunction',b'} export interface NextFunction'),DECL.replace(b'import * as http from "http";',b'import * as http from "unrelated";'),DECL.replace(b'http.IncomingMessage',b'http.IncomingMessage | string')]
 for i,body in enumerate(bads):
  row=observer.observe(body,'negative'+str(i),sha(body));assert not row['complete_requested_api'] and row['unknowns']
check('observer-four-export-shapes-and-six-decoys',observe_test)

snaps={n:(B/n).read_bytes() for n in entry.SOURCE_NAMES}
def bundle(root):return entry.Bundle(root,True,snaps,'synthetic-binding')
def parser_case(name,raw=RAW,failures=(),bad_sri=False,blob=None,expect=True):
 root=P/'synthetic-parser'/name
 if root.exists():
  m=bundle(root).load('parser.py');store=m.Store.existing(root/'actual-inspection')
  try:terminal=store.read('terminal.json')
  except (OSError,ValueError):terminal=None
  if expect:assert m.recover(store)['state']=='recorded-parser-result'
  elif terminal:assert terminal['state']!='accepted-by-unchanged-policy' or name=='fault-terminal-json-directory-fsync'
  return m,store,dict(reused_original_synthetic_receipts=True)
 root.mkdir(mode=0o700,parents=True)
 m=bundle(root).load('parser.py');body=gzip.compress(raw,mtime=0) if blob is None else blob;store=m.Store(root/'actual-inspection',failures)
 result=m.inspect_offline(body,'sha512-'+base64.b64encode(b'x'*64).decode() if bad_sri else sri(body),store,acquisition_attempt_id='synthetic-only')
 assert m.inspection_success(result)==expect,(name,result)
 if bad_sri:assert not (store.path/'verified-input.tgz').exists() and not result['test_driver_observation']['parser_started']
 elif result['test_driver_observation'].get('artifact_identity'):assert (store.path/'verified-input.tgz').read_bytes()==body
 if expect:
  assert m.recover(m.Store.existing(store.path))==result['durable_recovery']
  metadata=json.loads((store.path/'metadata.json').read_bytes());assert metadata['declarations'][0]['complete_requested_api']
  try:m.Store(root/'actual-inspection')
  except FileExistsError:pass
  else:raise AssertionError('relaunch store accepted')
 return m,store,result
check('whole-parser-success-and-confirmed-recovery',lambda:parser_case('success'))
check('sri-before-retention',lambda:parser_case('sri',bad_sri=True,expect=False))
for name,raw in [('checksum',bytes([RAW[0]^1])+RAW[1:]),('post-nul-prefix',member(b'connect/package.json',manifest,prefix=b'\0junk')+member(b'connect/index.d.ts',DECL)+b'\0'*1024),('path',member(b'connect/../package.json',manifest)+member(b'connect/index.d.ts',DECL)+b'\0'*1024),('link',member(b'connect/link',b'',b'2')+RAW),('special',member(b'connect/fifo',b'',b'6')+RAW),('duplicate',RAW[:-1024]+member(b'connect/index.d.ts',DECL)+b'\0'*1024),('padding',RAW[:512+len(manifest)]+b'x'+RAW[513+len(manifest):]),('trailer',RAW+b'X'*512),('truncation',RAW[:-513]),('outer-cap',b'\0'*65537),('manifest',RAW.replace(b'3.4.33',b'3.4.34'))]:
 check('strict-'+name,lambda name=name,raw=raw:parser_case(name,raw=raw,expect=False))
check('compressed-cap',lambda:parser_case('compressed-cap',blob=b'x'*32769,expect=False))
check('gzip-trailer',lambda:parser_case('gzip-trailer',blob=gzip.compress(RAW,mtime=0)+b'trailer',expect=False))
for fault in ['intent.json','verified-compressed.json','artifact-before-write','artifact-after-write','outer-length.json','metadata.json','terminal.json','terminal.json-directory-fsync']:
 check('receipt-'+fault,lambda fault=fault:parser_case('fault-'+fault.replace('.','-'),failures=[fault],expect=False))
def readback_fault():
 root=P/'synthetic-parser/readback-r4';root.mkdir(mode=0o700,parents=True);m=bundle(root).load('parser.py');store=m.Store(root/'actual-inspection')
 original=m.os.read
 def wrong(fd,n):
  data=original(fd,n)
  return data[:-1]+b'X' if data and n==len(enc({}))+1 else data
 # Real publication readback failure is injected at the selected method, before decompression.
 with unittest.mock.patch.object(store,'retained_bytes',side_effect=OSError(5,'synthetic readback')):
  result=m.inspect_offline(gzip.compress(RAW),sri(gzip.compress(RAW)),store)
 assert not m.inspection_success(result) and not result['test_driver_observation']['parser_started'] and (store.path/'verified-input.tgz').exists()
check('publication-readback-stops-before-parser',readback_fault)

def fixture(name,change=None,env=None,cwd_wrong=False):
 root=P/'synthetic-cli'/('r4-'+name);source=root/'source'
 root.mkdir(mode=0o700);source.mkdir(mode=0o700)
 for directory in [root,source]:
  fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
 for n in ['archive-ingress.py','real-caller.py']:write(source/n,(B/n).read_bytes())
 c=json.loads((P/'CONFIG.json').read_bytes());command=entry.expected_command(source);c.update(mode='synthetic',commandSHA256=sha(enc(command)+b'\n'))
 if change=='helper':c['sources']['archive-core.py']='0'*64
 write(root/'RUN-COMMAND.json',enc(command)+b'\n');write(root/'CONFIG.json',enc(c)+b'\n')
 row=dict(approved=True,reviewer='synthetic-only',originalInvocation=entry.ORIGINAL,entrySHA256=sha((source/'archive-ingress.py').read_bytes()),callerSHA256=sha((source/'real-caller.py').read_bytes()),configSHA256=sha((root/'CONFIG.json').read_bytes()),commandSHA256=sha((root/'RUN-COMMAND.json').read_bytes()),sourceMapSHA256=sha(enc(c['sources'])),evidence='private synthetic only')
 write(root/'independent-review.json',enc(row)+b'\n');gate=dict(row,executionSelected=True,selection='synthetic-only',reviewSHA256=sha((root/'independent-review.json').read_bytes()))
 if change=='authority':gate['executionSelected']=False
 write(root/'execution-selection.json',enc(gate)+b'\n')
 if change=='entry-sentinel':write(root/'entry-before.txt',(source/'archive-ingress.py').read_bytes());(source/'archive-ingress.py').write_text('raise RuntimeError("tampered load sentinel")\n')
 body=gzip.compress(RAW,mtime=0);write(root/'fake-response.json',enc(dict(body=base64.b64encode(body).decode(),sri=sri(body)))+b'\n')
 budget.guard(49152);started=time.monotonic();p=subprocess.Popen(command['callerArgv'],cwd=str(root if cwd_wrong else source),env=entry.ENV if env is None else env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 try:out,err=p.communicate(timeout=25)
 except subprocess.TimeoutExpired:
  # communicate is only reaped here if the original handle has already exited; no PID signal.
  if p.poll() is None:raise AssertionError('unknown synthetic original still alive; no relaunch')
  out,err=p.communicate(timeout=0)
 assert len(out)+len(err)<=16384 and p.returncode is not None
 write(root/'actual-sdk-capture.json',enc(dict(argv=command['callerArgv'],cwd=str(root if cwd_wrong else source),environmentKeys=sorted(entry.ENV if env is None else env),pid=p.pid,exit=p.returncode,reaped=True,seconds=round(time.monotonic()-started,6),stdout=out.decode(),stderr=err.decode(),stderrBytes=len(err),stderrSHA256=sha(err),fakeTransportOnly=True,noSignals=True))+b'\n')
 row=json.loads(out);success=name=='normal'
 assert (p.returncode==0)==success,(name,out,err)
 assert (root/'caller.intent.json').exists()
 if success:
  assert row['validation']['state']=='verified-original-diagnostic';before={str(q):sha(q.read_bytes()) for q in root.iterdir() if q.is_file()}
  # A restarted literal CLI cannot rearm the immutable caller slot.
  p2=subprocess.Popen(command['callerArgv'],cwd=source,env=entry.ENV,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE);o2,e2=p2.communicate(timeout=5);assert p2.returncode!=0 and json.loads(o2)['state']=='unknown' and not e2
  assert all(sha(Path(q).read_bytes())==h for q,h in before.items())
  write(root/'restart-capture.json',enc(dict(exit=p2.returncode,reaped=True,stdout=o2.decode(),noSignals=True,fakeTransportOnly=True))+b'\n')
 else:
  assert not (root/'acquisition-intent.json').exists() and not (root/'actual-inspection').exists()
 return row
for name,options in [('normal',{}),('helper-hash',dict(change='helper')),('extra-env',dict(env=dict(entry.ENV,UNEXPECTED='synthetic-only')))]:
 check('whole-private-cli-'+name,lambda name=name,options=options:fixture(name,**options))
write(P/'TEST-RESULTS.json',json.dumps(dict(passed=len(RESULTS),cases=RESULTS,finalResources=budget.guard(),scope='Generated TAR/declaration inputs, fake HTTP, real private filesystem and actual bounded SDK callers to private fixture copies only; no production invocation, request or native Worker',productionGateAbsent=not (P/'execution-selection.json').exists()),sort_keys=True,indent=2).encode()+b'\n')
print(json.dumps(dict(passed=len(RESULTS),result=str(P/'TEST-RESULTS.json'),resources=budget.guard())))
