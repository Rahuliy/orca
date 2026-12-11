"""One selected read-only retained-input interpretation, never acquisition or extraction."""
import base64,hashlib,json,os,re,stat,sys,types,zlib
from pathlib import Path
B=Path(__file__).absolute().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v24-2026-12-04');V=P.parent/'pmg-native-fixed-action-v23-2026-12-04'
ORIGINAL='1957e93e-58e4-4860-93c2-24e2a32be915';SELECTION='msg_10f72c82b0b8';sha=lambda b:hashlib.sha256(b).hexdigest();encode=lambda x:json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def read(path,cap=1048576):
 p=Path(path);fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  before=os.fstat(fd)
  if not stat.S_ISREG(before.st_mode) or before.st_size>cap:raise ValueError('INPUT_TYPE_CAP')
  b=b''
  while len(b)<=cap:
   part=os.read(fd,min(65536,cap+1-len(b)))
   if not part:break
   b+=part
  key=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
  if len(b)!=before.st_size or key(before)!=key(os.fstat(fd)) or key(before)!=key(p.lstat()):raise ValueError('INPUT_CHANGED')
  return b
 finally:os.close(fd)
def checked(pin):
 literal=Path(pin['path']);p=literal
 if 'realPath' in pin:
  if str(literal.resolve(strict=True))!=pin['realPath']:raise ValueError('INPUT_REAL_PATH')
  p=Path(pin['realPath'])
 s=p.lstat();b=read(p)
 if sha(b)!=pin['sha256'] or len(b)!=pin['bytes']:raise ValueError('INPUT_PIN')
 for k,actual in [('device',s.st_dev),('inode',s.st_ino)]:
  if k in pin and pin[k]!=actual:raise ValueError('INPUT_PHYSICAL_PIN')
 if 'realPath' in pin and str(p.resolve(strict=True))!=pin['realPath']:raise ValueError('INPUT_REAL_PATH')
 return b

def load(path,body,bindings=None):
 m=types.ModuleType(Path(path).name);m.__file__=str(path);m.__dict__.update(bindings or {});exec(compile(body,str(path),'exec'),m.__dict__);return m
budget=load(B/'stage-budget.py',read(B/'stage-budget.py'))
def save(name,value,cap=16384):
 data=encode(value)+b'\n'
 if len(data)>cap:raise ValueError('RECEIPT_CAP')
 budget.guard(len(data));fd=os.open(P/name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:
  at=0
  while at<len(data):
   n=os.write(fd,data[at:])
   if n<=0:raise ValueError('ZERO_WRITE')
   at+=n
  os.fsync(fd);s=os.fstat(fd);now=(P/name).lstat()
  if s.st_nlink!=1 or s.st_uid!=501 or (s.st_dev,s.st_ino)!=(now.st_dev,now.st_ino) or os.pread(fd,len(data)+1,0)!=data:raise ValueError('RECEIPT_IDENTITY_READBACK')
 finally:os.close(fd)
 fd=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
 return sha(data)
def slot(path):
 envelope=json.loads(read(path).split(b'\n',1)[0]);body=envelope['payload'].encode()
 if sha(body)!=envelope['sha256']:raise ValueError('SLOT_HASH')
 return json.loads(body)
def node_headers(content,base):
 source=content.decode();tokens=base.tokenize(source);opening=None
 for i in range(len(tokens)-3):
  if [x[1] for x in tokens[i:i+2]]==['declare','module'] and tokens[i+2][0]=='literal' and tokens[i+2][1][1:-1]=='http' and tokens[i+3][1]=='{':opening=i;break
 if opening is None:raise ValueError('NODE_HTTP_MODULE')
 def excerpt(ts):
  start,end=ts[0][2],ts[-1][3];s=source[start:end]
  if len(s.encode())>512:raise ValueError('NODE_HEADER_CAP')
  return dict(line=source.count('\n',0,start)+1,start_byte=len(source[:start].encode()),end_byte=len(source[:end].encode()),statement=s,excerpt_sha256=sha(s.encode()))
 result=dict(module=excerpt(tokens[opening:opening+4]),classes={});depth=1;i=opening+4
 while i<len(tokens) and depth:
  token=tokens[i]
  if depth==1 and token[1]=='class' and i+1<len(tokens) and tokens[i+1][1] in ('IncomingMessage','ServerResponse'):
   end=i
   while end<len(tokens) and tokens[end][1]!='{':end+=1
   if end==len(tokens):raise ValueError('NODE_CLASS_HEADER')
   name=tokens[i+1][1]
   if name in result['classes']:raise ValueError('NODE_CLASS_AMBIGUITY')
   result['classes'][name]=excerpt(tokens[i:end+1])
  if token[0]!='literal':depth+=int(token[1]=='{')-int(token[1]=='}')
  i+=1
 if set(result['classes'])!={'IncomingMessage','ServerResponse'}:raise ValueError('NODE_TARGETS_UNRESOLVED')
 return result

def main():
 step='I00-intent';result=dict(originalInterpretation=ORIGINAL,selection=SELECTION,state='unknown',relaunchAllowed=False,networkRequests=0)
 try:
  if sys.argv[1:] or os.getcwd()!=str(B):raise ValueError('LITERAL_ENTRY')
  config_bytes=read(P/'CONFIG.json');c=json.loads(config_bytes);budget.guard(32768)
  save('INTERPRETATION-INTENT.json',dict(result,configSHA256=sha(config_bytes),archiveSHA256=c['archive']['sha256'],oldAcquisitionOriginal='746eed42-48b6-47a2-9e7e-254999e1545d'))
  step='I10-qualified-sources';tests=json.loads(read(P/'TEST-RESULTS.json'))
  if tests['passed']!=19 or tests['observerSHA256']!=c['sources']['observer']['sha256'] or tests['testSourceSHA256']!=c['sources']['fixtures']['sha256']:raise ValueError('FIXTURE_QUALIFICATION')
  for pin in c['sources'].values():checked(pin)
  for pin in c['runtime']:checked(pin)
  keys=c['childContract'];v=os.environ.get('__CF_USER_TEXT_ENCODING','');match=re.fullmatch(keys['numericPattern'],v)
  if set(os.environ)!=set(keys['childKeys']) or any(os.environ.get(k)!=v for k,v in c['command']['environment'].items()) or sha(encode(sorted(os.environ)))!=keys['childKeySetSHA256'] or sha(v.encode())!=keys['addedValueSHA256'] or not match or int(match.group(1),16)!=os.getuid() or os.getuid()!=501:raise ValueError('SDK_ENVIRONMENT')
  step='I20-original-receipts';actual_seal=json.loads(checked(c['actualSeal']));rows=[]
  for name in c['receiptNames']:
   p=V/name;b=read(p);s=p.lstat()
   if s.st_uid!=501 or s.st_nlink!=1:raise ValueError('ORIGINAL_RECEIPT_IDENTITY')
   rows.append(dict(path=name,bytes=len(b),sha256=sha(b)))
  if len(rows)!=13 or sha(b''.join(encode(row)+b'\n' for row in sorted(rows,key=lambda x:x['path'])))!=actual_seal['treeSHA256']:raise ValueError('ORIGINAL_RECEIPT_TREE')
  for pin in c['authority']:checked(pin)
  caller=slot(V/'caller.status.bin');ingress=slot(V/'ingress.status.bin');acquisition=json.loads(read(V/'acquisition-terminal.json'));oldmeta=json.loads(read(V/'actual-inspection/metadata.json'));checkpoint=json.loads(read(V/'actual-inspection/outer-length.json'));terminal=json.loads(read(V/'actual-inspection/terminal.json'))
  if caller['validation']['state']!='verified-original-diagnostic' or not caller['originalHandleReaped'] or caller['exit']!=0 or ingress['observation']!=acquisition or acquisition['request_count']!=1 or acquisition['status']!=200 or acquisition['state']!='accepted-diagnostic' or acquisition['original_invocation']!='746eed42-48b6-47a2-9e7e-254999e1545d' or checkpoint['outer_sha256']!=c['outer']['sha256'] or checkpoint['measured_outer_bytes']!=c['outer']['bytes'] or terminal['state']!='accepted-by-unchanged-policy':raise ValueError('ORIGINAL_AUTHENTICATION')
  step='I30-node-inputs';node={Path(pin['path']).name:checked(pin) for pin in c['nodeInputs']};package=json.loads(node['package.json']);project=checked(c['project']);lock=checked(c['lock'])
  if package['name']!='@types/node' or package['version']!='24.19.2' or package['types']!='index.d.ts':raise ValueError('NODE_PACKAGE')
  base=load(c['sources']['baseObserver']['path'],checked(c['sources']['baseObserver']));observer=load(c['sources']['observer']['path'],checked(c['sources']['observer']),{'BASE':base})
  targets=node_headers(node['http.d.ts'],base)
  if targets['module']['line']!=42 or targets['classes']['IncomingMessage']['line']!=1307 or targets['classes']['ServerResponse']['line']!=832:raise ValueError('NODE_CONTEXT_PIN')
  step='I40-authenticated-retained-input';blob=checked(c['archive']);s=Path(c['archive']['path']).lstat()
  if s.st_nlink!=1 or s.st_uid!=501 or len(blob)>32768 or 'sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode()!=c['sri']:raise ValueError('ORIGINAL_SRI')
  step='I50-single-bounded-decompression';inflate=zlib.decompressobj(31);raw=inflate.decompress(blob,65537)
  if len(raw)>65536 or not inflate.eof or inflate.unconsumed_tail or inflate.unused_data or len(raw)!=c['outer']['bytes'] or sha(raw)!=c['outer']['sha256']:raise ValueError('OUTER_PIN_OR_CAP')
  save('OUTER-CHECKPOINT.json',dict(originalInterpretation=ORIGINAL,archiveSHA256=sha(blob),outerBytes=len(raw),outerSHA256=sha(raw),singleDecompression=True,extraction=False))
  step='I60-strict-readonly-interpretation'
  class Bound:
   def load(self,name):
    if name!='declaration-observation.py':raise ValueError('UNSELECTED_LOCAL_EDGE')
    return observer
  strict=load(c['sources']['strictPolicy']['path'],checked(c['sources']['strictPolicy']),{'BOUND':Bound()});parsed=strict.parse_verified_raw(raw,blob,c['sri'])
  declarations=[x for x in parsed['declarations'] if x['name']=='connect/index.d.ts']
  if len(declarations)!=1 or declarations[0]['bytes']!=3428 or declarations[0]['sha256']!=c['declarationSHA256']:raise ValueError('SELECTED_DECLARATION')
  decl=declarations[0];node_evidence=dict(version=package['version'],packageMetadata={k:package.get(k) for k in ['name','version','types','typeScriptVersion','typesVersions','dependencies','peerDependencies']},httpFileSHA256=sha(node['http.d.ts']),lexicalTargets=targets,indexHttpReference=[dict(line=i+1,statement=line,sha256=sha(line.encode())) for i,line in enumerate(node['index.d.ts'].decode().splitlines()) if line.strip()=='/// <reference path="http.d.ts" />'],importsUnfollowed=c['nodeDirectEdges'],publisherSRIReference=c['nodePublisherSRI'],publisherArchiveNewlyVerified=False)
  lock_lines=lock.decode().splitlines();undici_blocks=[]
  for i,line in enumerate(lock_lines):
   if line.strip() in ("'undici-types@7.24.6':",'undici-types@7.24.6:'):
    block=[line]
    for extra in lock_lines[i+1:i+8]:
     if not extra.strip():break
     block.append(extra)
    undici_blocks.append(dict(line=i+1,statement='\n'.join(block)))
  inventory=dict(nodeAvailable=c['nodeInputs'],nodeLock=c['lock'],nodeIntegrityReference=c['nodePublisherSRI'],connectAvailableOnlyAsRetainedArchive=c['archive'],connectDeclarationSHA256=c['declarationSHA256'],connectPackageClaims=parsed['package_claims'],undici=dict(requiredByNode=package['dependencies'].get('undici-types'),lockVersion='7.24.6',lockBlocks=undici_blocks,physicalRoot=None,currentDeclarationBytesQualified=False,absenceNotEstablished=True),remaining=['No approved compiler-readable binding for this retained connect declaration; no materialization/alias performed','Node complete declaration/library/read closure remains unqualified, including undici-types7.24.6 and unfollowed http imports; no transitive expansion','Earlier Express/Body-parser archived declarations and selected-source/compiler closure remain unqualified here; no complete missing-module list or semantic success is claimed'],noCompatibilityOrSemantics=True)
  result.update(state='observed-retained-linkage',archiveBytes=len(blob),archiveSHA256=sha(blob),outerBytes=len(raw),outerSHA256=sha(raw),declaration=decl,node=node_evidence,remainingInputs=inventory,compatibilityQualified=False,semanticCheck=False,operationalAdmission=False,resources=budget.guard())
  result_sha=save('INTERPRETATION-RESULT.json',result)
  save('TERMINAL.json',dict(originalInterpretation=ORIGINAL,state='recorded-offline-result',resultSHA256=result_sha,archiveSHA256=sha(blob),relaunchAllowed=False,networkRequests=0))
  print(json.dumps(dict(state=result['state'],originalInterpretation=ORIGINAL,completeLexicalLinkage=decl['complete_requested_api'],resultSHA256=result_sha,compatibilityQualified=False,resources=budget.guard())))
  return 0
 except BaseException as error:
  failed=dict(originalInterpretation=ORIGINAL,state='unknown',step=step,errorType=type(error).__name__,errno=getattr(error,'errno',None),relaunchAllowed=False,networkRequests=0)
  try:save('TERMINAL.json',failed)
  except BaseException:failed['terminalPersistence']='unknown'
  print(json.dumps(failed));return 1
if __name__=='__main__':raise SystemExit(main())
