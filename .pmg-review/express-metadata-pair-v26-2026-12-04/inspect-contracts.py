"""Read only the already pinned package/entry/interface evidence; no compiler import."""
import hashlib,json,os,stat,types
from pathlib import Path
B=Path(__file__).absolute().parent
W=B.parents[1]
R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews')
P=R/'pmg-native-fixed-action-v26-2026-12-04'
V=R/'pmg-native-fixed-action-v25-2026-12-04'
budget=types.ModuleType('budget');exec(compile((B/'stage-budget.py').read_bytes(),str(B/'stage-budget.py'),'exec'),budget.__dict__)
sha=lambda data:hashlib.sha256(data).hexdigest()
def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':')).encode()+b'\n'
def read(path,cap=8388608):
 path=Path(path);fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  initial=os.fstat(fd)
  if not stat.S_ISREG(initial.st_mode) or initial.st_size>cap:raise ValueError('INPUT_KIND_CAP')
  parts=[];count=0
  while True:
   part=os.read(fd,min(65536,cap+1-count))
   if not part:break
   count+=len(part)
   if count>cap:raise ValueError('INPUT_CAP')
   parts.append(part)
  key=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
  if count!=initial.st_size or key(initial)!=key(os.fstat(fd)) or key(initial)!=key(path.lstat()):raise ValueError('INPUT_CHANGED')
  return b''.join(parts)
 finally:os.close(fd)
def pin(path,expected=None,large=False):
 literal=Path(path);physical=literal.resolve(strict=True);s=physical.stat();h=hashlib.sha256()
 if large:
  fd=os.open(physical,os.O_RDONLY|os.O_NOFOLLOW);count=0
  try:
   before=os.fstat(fd)
   while True:
    piece=os.read(fd,65536)
    if not piece:break
    count+=len(piece);h.update(piece)
   after=os.fstat(fd)
   fields=lambda x:(x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns)
   if count!=s.st_size or fields(s)!=fields(before) or fields(s)!=fields(after) or fields(s)!=fields(physical.lstat()):raise ValueError('PIN_CHANGED')
  finally:os.close(fd)
 else:h.update(read(physical))
 result=dict(path=str(literal),realPath=str(physical),device=s.st_dev,inode=s.st_ino,bytes=s.st_size,sha256=h.hexdigest())
 if expected:
  for k in ['realPath','device','inode','bytes','sha256']:
   if k in expected and result[k]!=expected[k]:raise ValueError('PIN_MISMATCH:'+k)
 return result
def save(name,value):
 body=encoded(value)
 if len(body)>65536:raise ValueError('OUTPUT_CAP')
 budget.guard(len(body));fd=os.open(P/name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:
  at=0
  while at<len(body):
   n=os.write(fd,body[at:])
   if n<=0:raise OSError('ZERO_WRITE')
   at+=n
  os.fsync(fd)
  if os.pread(fd,len(body)+1,0)!=body:raise ValueError('OUTPUT_READBACK')
 finally:os.close(fd)
 fd=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
 try:os.fsync(fd)
 finally:os.close(fd)
 return sha(body)
def statements(path,terms):
 body=read(path);lines=body.decode().splitlines();selected=[]
 for i,line in enumerate(lines):
  if any(term in line for term in terms):selected.append(dict(line=i+1,statement=line[:450]))
 return dict(pin=pin(path),selectedStatements=selected[:64])
budget.guard(65536)
history=json.loads(read(B/'HISTORY-PINS.json'));history_verified=0
for row in history['files']:
 assert pin(row['path'])['sha256']==row['sha256'];history_verified+=1
manifest=json.loads(read(V/'MANIFEST.json'));v25_verified=0
for row in manifest['files']:
 path=Path(manifest['roots'][row['root']])/row['path'];body=read(path)
 assert len(body)==row['bytes'] and sha(body)==row['sha256'];v25_verified+=1
contracts=json.loads(read(V/'COMPILER-CONTRACTS.json'))
qualifications=json.loads(read(V/'EDGE-AND-INTERFACE-QUALIFICATIONS.json'))
graph=json.loads(read(V/'DECLARED-GRAPH.json'))
archive=json.loads(read(V/'RETAINED-PACKAGE-EVIDENCE.json'))
source_pins=json.loads(read(V/'SOURCE-COMMAND-PINS.json'))
project=pin(W/'package.json',source_pins['selectedProject']['pin'])
lock=pin(W/'pnpm-lock.yaml',source_pins['selectedProject']['lock'])
lock_text=read(W/'pnpm-lock.yaml').decode()
prepared=[]
for row in qualifications['priorPreparedMetadataReferences']:
 prepared.append(pin(row['path'],row))
missing=[]
for row in archive['unqualifiedDirectPackages']:
 root=Path(row['selectedRoot'])
 try:s=root.lstat();present=True;root_status=dict(device=s.st_dev,inode=s.st_ino,bytes=s.st_size,kind='symlink' if stat.S_ISLNK(s.st_mode) else 'other')
 except FileNotFoundError:present=False;root_status=dict(errno=2,status='absent-only-at-selected-literal')
 exact_lines=[dict(line=i+1,statement=line) for i,line in enumerate(lock_text.splitlines()) if line.startswith('  ') and not line.startswith('    ') and row['package']+'@' in line]
 missing.append(dict(package=row['package'],requiredRange=row['requiredRange'],selectedRoot=str(root),rootPresent=present,rootObservation=root_status,lockMatches=exact_lines,preparedPathMatches=qualifications['missingPackagePreparedPathMatches'][row['package']],qualifiedVersion=None,publisherSRI=None,scope='Only selected literal roots/lock and three pinned prepared manifests; no global absence claim or orphan/catalog sweep'))
node=Path(graph['roots']['node']);ts=Path(contracts['package']['pin']['path']).parent
native_lib=Path(contracts['libRoot']);undici=Path(graph['roots']['undici'])
package_pins=[]
for row in [graph['packageMetadata']['node']['pin'],graph['packageMetadata']['undici']['pin'],contracts['package']['pin'],contracts['platform']['pin']]:package_pins.append(pin(row['path'],row))
native=pin(contracts['physicalNativeExecutable']['path'],contracts['physicalNativeExecutable'],large=True)
node_executable=pin(contracts['earlierPreflightNodeAliasObservedOnly']['path'],contracts['earlierPreflightNodeAliasObservedOnly'],large=True)
matched_contracts=[]
for row in contracts['contracts']+qualifications['compilerAPIContracts']:
 matched_contracts.append(pin(row['pin']['path'],row['pin']))
root_node_index=statements(node/'index.d.ts',['reference lib=','reference path='])
node_package=json.loads(read(node/'package.json'))
undici_package=json.loads(read(undici/'package.json'))
float16=qualifications['actualUnresolvedInputContract']
assert not Path(float16['expectedLiteralCandidate']).exists()
present_float=pin(native_lib/'lib.es2025.float16.d.ts')
assert present_float['sha256']==float16['presentDifferentLibrary']['sha256']
branch_files=[]
for rel in ['index.d.ts','ts5.6/index.d.ts','ts5.7/index.d.ts']:
 f=next(row for row in graph['files'] if row[0]=='node' and row[1]==rel)
 branch_files.append(pin(node/rel,dict(device=f[2],inode=f[3],bytes=f[4],sha256=f[5])))
scoped_link=Path(contracts['platformDirectoryLiteral'])
assert scoped_link.is_symlink() and os.readlink(scoped_link)==contracts['platformDirectoryLinkText']
scoped_target=pin(contracts['platformBinding']['path'],contracts['platformBinding'])
api_surface=statements(ts/'dist/api/compilerOptions.d.ts',['incremental?','composite?','declaration?','declarationMap?','emitDeclarationOnly?','inlineSourceMap?','sourceMap?','noEmit?','noCheck?','noResolve?','skipLibCheck?','skipDefaultLibCheck?','libReplacement?','strict?','target?','module?','moduleResolution?','traceResolution?','listFiles?','paths?','types?','typeRoots?','lib?'])
node_graph_references=[e for e in graph['edges'] if e[0]==0 and e[1]=='reference-lib']
local=dict(selection='msg_fc15b90dc7e8',readOnly=True,noArchiveInterpretation=True,sourceProject=project,lock=lock,expressAuthority=archive['express'],missingDirectRequirements=missing,preparedReferences=prepared,firstBlocker='No exact publisher descriptor/version/SRI and authenticated declaration/API graph for either direct requirement in selected evidence',futureMetadataOnly=True)
local_hash=save('LOCAL-INPUT-FINDINGS.json',local)
compiler=dict(selection='msg_fc15b90dc7e8',packagePins=package_pins,nativeExecutable=native,nodeExecutable=node_executable,matchedNamedContracts=matched_contracts,branchMetadata=node_package.get('typesVersions'),defaultTypes=node_package.get('types'),branchFileCandidates=branch_files,selectedBranch=None,nodeIndexReferences=root_node_index,nodeGraphReferenceLibCandidates=node_graph_references,float16=dict(literal='esnext.float16',literalCandidate=float16['expectedLiteralCandidate'],literalPresent=False,differentPresentFile=present_float,aliasOrSubstitutionQualified=False),supportedOptionSurface=api_surface,scopedPlatformBinding=dict(link=str(scoped_link),linkText=os.readlink(scoped_link),target=scoped_target),undici=dict(packagePin=package_pins[1],types=undici_package.get('types'),dependencies=undici_package.get('dependencies'),localPackageLayout=qualifications['nodeUndiciExistingPackageLayout']),sourceGap='The authenticated packaged JS wrappers select the native executable; named API option/FS docs do not implement/prove native7 typesVersions matcher/default, lib-name aliases or scoped declaration lookup. No locally authenticated matching native implementation was supplied in these selected roots. No broad source sweep or new acquisition.',VFSBoundary='Existing helper readFile miss returns undefined; named local fs.d.ts says undefined falls back to real FS. It is not selected as a fail-closed read boundary.',noCompilerResolverAPIOrNodeExecution=True)
compiler_hash=save('COMPILER-LOCAL-REVIEW.json',compiler)
app=json.loads(read(R/'pmg-native-fixed-action-correction-2026-12-04/source-manifest.json'));app_result=[]
for row in app['files']:
 actual=pin(W/row['path']);assert actual['sha256']==row['afterSHA256'];app_result.append(dict(path=row['path'],sha256=actual['sha256']))
save('PRESERVATION-READBACK.json',dict(historyDirectPinsVerified=history_verified,v25LeavesVerified=v25_verified,v25Manifest=pin(V/'MANIFEST.json'),v25RootReview=pin(V/'ROOT-REVIEW.md'),appSources=app_result,noPriorWrites=True,noOldTestsRerun=True,noNativeCompilerOrNodeInvocations=True,localFindingsSHA256=local_hash,compilerReviewSHA256=compiler_hash,resource=budget.guard()))
print(json.dumps(dict(historyVerified=history_verified,v25LeavesVerified=v25_verified,appSourcesVerified=len(app_result),compilerNamedContractsVerified=len(matched_contracts),localFindingsSHA256=local_hash,compilerReviewSHA256=compiler_hash,resources=budget.guard())))
