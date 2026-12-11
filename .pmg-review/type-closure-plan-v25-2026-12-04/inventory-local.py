"""Finite local declaration/contract inventory; never loads a compiler or resolver."""
import collections,hashlib,json,os,re,stat,types
from pathlib import Path
B=Path(__file__).absolute().parent;P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v25-2026-12-04');W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');R=P.parent
sha=lambda b:hashlib.sha256(b).hexdigest();enc=lambda x:json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def module(n):
 m=types.ModuleType(n);exec(compile((B/n).read_bytes(),str(B/n),'exec'),m.__dict__);return m
budget=module('stage-budget.py');scanner=module('declaration-edges.py')
def read(path,cap=8388608):
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  a=os.fstat(fd)
  if not stat.S_ISREG(a.st_mode) or a.st_size>cap:raise ValueError('INPUT_TYPE_CAP')
  value=b''
  while len(value)<=cap:
   data=os.read(fd,min(65536,cap+1-len(value)))
   if not data:break
   value+=data
  key=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)
  if len(value)!=a.st_size or key(a)!=key(os.fstat(fd)) or key(a)!=key(Path(path).lstat()):raise ValueError('INPUT_CHANGED')
  return value
 finally:os.close(fd)
def pin(path,stream=False):
 literal=Path(path);p=literal.resolve(strict=True);s=p.stat();h=hashlib.sha256()
 if stream:
  fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW)
  try:
   count=0
   while True:
    data=os.read(fd,65536)
    if not data:break
    count+=len(data);h.update(data)
   after=os.fstat(fd)
  finally:os.close(fd)
  if count!=s.st_size or (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns):raise ValueError('STREAM_INPUT_CHANGED')
 else:h.update(read(p))
 return dict(path=str(literal),realPath=str(p),bytes=s.st_size,device=s.st_dev,inode=s.st_ino,sha256=h.hexdigest(),symlink=literal.is_symlink(),linkText=os.readlink(literal) if literal.is_symlink() else None)
def save(n,x,cap=196608):
 data=enc(x)+b'\n'
 if len(data)>cap:raise ValueError('OUTPUT_BOUND:'+n+':'+str(len(data)))
 budget.guard(len(data));fd=os.open(P/n,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:
  at=0
  while at<len(data):count=os.write(fd,data[at:]);assert count>0;at+=count
  os.fsync(fd);assert os.pread(fd,len(data)+1,0)==data
 finally:os.close(fd)
 fd=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);os.fsync(fd);os.close(fd)
 return sha(data)
def lock_blocks(text,name):
 lines=text.splitlines();result=[]
 for i,line in enumerate(lines):
  if line.startswith('  ') and not line.startswith('    ') and line.strip().strip(':').strip("'")==name:
   block=[line]
   for tail in lines[i+1:]:
    if not tail.strip() or tail.startswith('  ') and not tail.startswith('    '):break
    block.append(tail)
   result.append(dict(line=i+1,statement='\n'.join(block)))
 return result
budget.guard(131072)
tests=json.loads(read(P/'SCANNER-TESTS-FINAL-2.json'));assert tests['passed']==16 and tests['scannerSHA256']==sha(read(B/'declaration-edges.py'))
v24=json.loads(read(R/'pmg-native-fixed-action-v24-2026-12-04/CONFIG.json'));node_root=Path(v24['nodeInputs'][0]['path']).parent
for expected in v24['nodeInputs']+[v24['project'],v24['lock']]:
 now=pin(expected['path']);assert all(now[k]==expected[k] for k in ['realPath','bytes','device','inode','sha256'])
preflight=json.loads(read(R/'pmg-native-platform-workspace-preflight-2026-12-04.json'));ts_root=Path(preflight['cached_test_inputs']['typescript']['realpath']);assert pin(ts_root/'package.json')['sha256']==preflight['cached_test_inputs']['typescript']['manifestSHA256']
undici_root=Path('/Users/rahuliyer/Library/pnpm/store/v11/links/@/undici-types/7.24.6/30ea006679705fe919556a5520c5544115ffda0be613f70908896e71e74ded4a/node_modules/undici-types')
platform_root=Path('/Users/rahuliyer/Library/pnpm/store/v11/links/@typescript/typescript-darwin-arm64/7.0.2/a440455258c49c5f58f7ec37a4f1c00f8c7a6875461f712551cd92964fd8865e/node_modules/@typescript/typescript-darwin-arm64')
roots={'node':node_root.resolve(strict=True),'undici':undici_root.resolve(strict=True),'compilerLib':(platform_root/'lib').resolve(strict=True)}
packages={name:json.loads(read(root/'package.json')) for name,root in [('node',node_root),('undici',undici_root),('typescript',ts_root),('platform',platform_root)]}
assert packages['undici']['name']=='undici-types' and packages['undici']['version']=='7.24.6' and packages['undici']['types']=='index.d.ts'
assert packages['node']['version']=='24.19.2' and packages['typescript']['version']==packages['platform']['version']=='7.0.2' and packages['typescript']['gitHead']==packages['platform']['gitHead']=='2bd066d87f5bafd315be9f40889d0a60b9e58e0b'
lock_text=read(W/'pnpm-lock.yaml').decode();source_meta={name:dict(pin=pin(root/'package.json'),metadata={k:package.get(k) for k in ['name','version','types','typings','exports','typesVersions','typeScriptVersion','dependencies','peerDependencies','optionalDependencies','gitHead','os','cpu','engines']}) for name,root,package in [('node',node_root,packages['node']),('undici',undici_root,packages['undici']),('typescript',ts_root,packages['typescript']),('platform',platform_root,packages['platform'])]}
for name,key in [('node','@types/node@24.19.2'),('undici','undici-types@7.24.6'),('typescript','typescript@7.0.2'),('platform','@typescript/typescript-darwin-arm64@7.0.2')]:source_meta[name]['lockBlocks']=lock_blocks(lock_text,key)
source_meta['undici']['satisfiesObservedNodeNumericRange']=packages['node']['dependencies']['undici-types']=='>=7.24.0 <7.24.7'
source_meta['undici']['archiveProvenance']='Publisher SRI is lock reference only; local physical file hashes measured, no archive read/SRI verification/materialization'
# Static candidate graphs include conditional branches; no compiler chooses one here.
queue=collections.deque();queued=set();seeds=[];files=[];ids={};raw_edges=[];ambient=collections.defaultdict(set);unresolved=[];branch_candidates=[]
def add(root,relative,why):
 candidate=Path(os.path.normpath(str(roots[root]/relative)))
 if not candidate.is_relative_to(roots[root]):return None,'outside-selected-root'
 if not candidate.is_file():return None,'absent-selected-candidate'
 physical=candidate.resolve(strict=True)
 if not physical.is_relative_to(roots[root]):return None,'symlink-outside-selected-root'
 key=(root,str(candidate.relative_to(roots[root])))
 if key not in queued:queued.add(key);queue.append(key)
 return key,'physical-declaration-candidate'
for rel,condition in [('index.d.ts','root/default candidate; active branch unproved'),('ts5.6/index.d.ts','metadata <=5.6 conditional candidate'),('ts5.7/index.d.ts','metadata <=5.7 conditional candidate')]:
 key,status=add('node',rel,condition);branch_candidates.append(dict(path=rel,condition=condition,status=status))
 if key:seeds.append([key[0],key[1],condition])
for root,rel,why in [('undici','index.d.ts','exact selected package types entry'),('compilerLib','lib.esnext.d.ts','prior selected config ESNext potential root'),('compilerLib','lib.dom.d.ts','prior selected config DOM potential root'),('compilerLib','lib.dom.iterable.d.ts','prior selected config DOM.Iterable potential root')]:
 key,status=add(root,rel,why)
 if key:seeds.append([key[0],key[1],why])
 else:unresolved.append(dict(entry=[root,rel],status=status))
while queue:
 if len(files)>512:raise ValueError('DECLARATION_FILE_CAP')
 root,rel=queue.popleft();path=roots[root]/rel;body=read(path,4194304);before=pin(path);scan=scanner.scan(body.decode('utf-8'));identifier=len(files);ids[(root,rel)]=identifier;files.append([root,rel,before['device'],before['inode'],before['bytes'],before['sha256']])
 for name in scan['ambientModules']:ambient[name].add((root,rel))
 for edge in scan['edges']:
  spec=edge['specifier'];kind=edge['kind'];targets=[];status='unqualified';candidates=[]
  if edge.get('escaped') or kind.startswith('unsupported'):status='unsupported-literal-or-directive'
  elif kind=='reference-policy':status='policy-only-not-dependency'
  elif kind=='reference-lib':candidates=[('compilerLib','lib.'+spec+'.d.ts')];status='literal-library-filename-candidate-not-resolver-proof'
  elif kind=='reference-types':
   if spec=='node':candidates=[('node','index.d.ts')];status='type-package-metadata-entry-candidate'
   elif spec=='undici-types':candidates=[('undici','index.d.ts')];status='type-package-metadata-entry-candidate'
   else:status='unqualified-type-package'
  elif kind=='reference-path':candidates=[(root,str(Path(rel).parent/spec))];status='literal-reference-path'
  elif spec and spec.startswith('.'):
   name=str(Path(rel).parent/spec)
   if name.endswith('.d.ts'):poss=[name]
   elif name.endswith('.js'):poss=[name[:-3]+'.d.ts']
   elif name.endswith('.ts'):poss=[name[:-3]+'.d.ts']
   else:poss=[name+'.d.ts',name+'/index.d.ts']
   candidates=[(root,x) for x in poss];status='finite-relative-declaration-candidates-not-resolver-proof'
  elif spec=='undici-types' or spec and spec.startswith('undici-types/'):
   suffix=spec[len('undici-types/'):]+'.d.ts' if spec!='undici-types' else 'index.d.ts';candidates=[('undici',suffix)];status='exact-package-metadata-entry-candidate'
  else:status='ambient-or-unqualified-bare-module'
  absent=[]
  for target_root,target_rel in candidates:
   key,observed=add(target_root,target_rel,kind)
   if key:targets.append(key)
   else:absent.append([target_root,target_rel,observed])
  if candidates and not targets:unresolved.append(dict(fromFile=[root,rel],kind=kind,specifier=spec,attempts=absent))
  if status.startswith('unsupported') or status in ('unqualified-type-package',):unresolved.append(dict(fromFile=[root,rel],kind=kind,specifier=spec,status=status))
  raw_edges.append(dict(source=(root,rel),kind=kind,specifier=spec,line=edge['line'],byte=edge['start'],targets=targets,status=status))
# Bare module declarations were inventoried from actual referenced files, including augmentations.
edges=[]
for e in raw_edges:
 targets=e['targets']
 if e['status']=='ambient-or-unqualified-bare-module':
  targets=sorted(ambient.get(e['specifier'],set()))
  if not targets:unresolved.append(dict(fromFile=list(e['source']),kind=e['kind'],specifier=e['specifier'],status='no-ambient-declaration-in-selected-graph'))
 edges.append([ids[e['source']],e['kind'],e['specifier'],e['line'],e['byte'],[ids[t] for t in targets if t in ids],e['status']])
manifest=dict(scope='Conservative declared-file candidate union; not actual compiler resolution or a closed semantic input set',roots={k:str(v) for k,v in roots.items()},fileColumns=['root','relativePath','device','inode','bytes','sha256'],files=files,edgeColumns=['sourceFileID','kind','specifier','line','characterOffset','targetCandidateFileIDs','status'],edges=edges,ambientModules={k:sorted(ids[t] for t in v) for k,v in ambient.items()},seeds=seeds,nodeBranchCandidates=branch_candidates,selectedNodeBranch=None,branchQualification='TypeScript7 packaged native matcher/default behavior not present in inspected local wrapper/API documentation; metadata ranges alone are not branch proof',unresolved=unresolved,packageMetadata=source_meta,sourceProject=pin(W/'package.json'),lock=pin(W/'pnpm-lock.yaml'),scannerSHA256=sha(read(B/'declaration-edges.py')),compilerInvoked=False,resolverInvoked=False,packageMaterialized=False)
manifest_hash=save('DECLARED-GRAPH.json',manifest)
# Pin relevant local compiler interface/entry contracts as text only.
contracts=[]
for name in ['package.json','bin/tsc','lib/tsc.js','lib/getExePath.js','lib/version.cjs','dist/api/compilerOptions.d.ts','README.md']:
 path=ts_root/name;body=read(path);lines=body.decode().splitlines();selected=[]
 for i,line in enumerate(lines):
  if any(key in line for key in ['typesVersions','versionMajorMinor','getExePath','execFileSync','execve','expectedPackage','platformPackageName','import.meta.resolve','exeDir =','path.join(exeDir','paths?:','typeRoots?:','types?:','lib?:','noEmit?:','noCheck?:','noResolve?:','skipLibCheck?:','incremental?:','strict?:']):selected.append(dict(line=i+1,statement=line[:400]))
 contracts.append(dict(pin=pin(path),selectedStatements=selected[:32]))
sibling=ts_root.parent/'@typescript/typescript-darwin-arm64';native_pin=pin(platform_root/'lib/tsc',stream=True)
compiler=dict(package=source_meta['typescript'],platform=source_meta['platform'],contracts=contracts,physicalNativeExecutable=native_pin,nativeExecutableInvoked=False,platformBinding=pin(sibling/'package.json'),platformDirectoryLiteral=str(sibling),platformDirectoryIsLink=sibling.is_symlink(),platformDirectoryLinkText=os.readlink(sibling) if sibling.is_symlink() else None,observedArchitecture=os.uname().machine,officialWrapperDelegatesNative=True,libRoot=str(roots['compilerLib']),nativeTypesVersionsImplementationQualified=False,typesVersionsContractBlocker='Inspected packaged JS entry/helpers/version/API option declarations and README do not contain the native matcher/default branch implementation; matching source or authoritative version-specific contract is still required',oldDirectNodeLiteral=dict(path='/usr/local/bin/node24.14.1',present=Path('/usr/local/bin/node24.14.1').exists(),noFallbackExecuted=True),sourceScope='Only named compiler entry/helper/option/documentation and selected native executable identity; no recursive compiler runtime or Go source acquisition')
if Path('/usr/local/bin/node').exists():compiler['earlierPreflightNodeAliasObservedOnly']=pin('/usr/local/bin/node',stream=True)
compiler_hash=save('COMPILER-CONTRACTS.json',compiler,98304)
missing=[]
for package,range_ in [('@types/express-serve-static-core','^5.0.0'),('@types/serve-static','^2')]:
 name=package.split('/',1)[1];path=Path('/Users/rahuliyer/Library/pnpm/store/v11/links/@types')/name;missing.append(dict(package=package,requiredRange=range_,selectedRoot=str(path),rootPresent=path.exists(),lockBlocks=[line for line in lock_text.splitlines() if line.startswith('  ') and not line.startswith('    ') and line.strip().startswith("'"+package+'@')],qualifiedVersion=None,publisherIntegrity=None,absenceOfPackageNotEstablished=True,noSQLiteCatalogOrOrphanSweep=True))
express_path=R/'pmg-native-fixed-action-v13-2026-12-04/actual-result.json';express=json.loads(read(express_path))['result']['metadata'];body_result=R/'pmg-native-fixed-action-v17-2026-12-04/API-RESULT.json';body_result_present=body_result.exists();connect_result=R/'pmg-native-fixed-action-v24-2026-12-04/INTERPRETATION-RESULT.json'
archive_evidence=dict(express=dict(evidence=pin(express_path),claims=express['package_claims'],declarations=express['declarations'],warning='Line3 express import was not comment-qualified in original scanner and is NOT a proven dependency; actual lines8/9 and11/12/13 substantiate core/static/body-parser edges'),bodyParser=dict(evidence=pin(body_result) if body_result_present else pin(R/'pmg-native-fixed-action-v17-2026-12-04/RESULT.md'),claims=dict(name='@types/body-parser',version='2.2.0',types='index.d.ts',dependencies={'@types/connect':'*','@types/node':'*'},typeScriptVersion='5.6'),declarationSHA256='d62d7f03434af7e0c2a6843450118a7055a27c2764086976027ecff4030ac958'),connect=dict(evidence=pin(connect_result),claims=json.loads(read(connect_result))['remainingInputs']['connectPackageClaims'],declarationSHA256='e6ffa74698f0a1d23e4223242ed7dcdb89d02bbbb063a1930e9f91d0385abe16',linkageOnly=True),unqualifiedDirectPackages=missing,noArchiveDecompression=True,noPreparedBinding=True)
evidence_hash=save('RETAINED-PACKAGE-EVIDENCE.json',archive_evidence,32768)
print(json.dumps(dict(declaredFiles=len(files),edges=len(edges),unresolved=len(unresolved),graphSHA256=manifest_hash,compilerContractSHA256=compiler_hash,archiveEvidenceSHA256=evidence_hash,nodeBranchActive=None,undiciQualifiedLocalVersion='7.24.6',resources=budget.guard())))
