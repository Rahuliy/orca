"""Exclusive source-preparation seal; never creates a production authority or effect."""
import hashlib,json,os,stat,types
from pathlib import Path
B=Path(__file__).absolute().parent;W=B.parents[1];R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v26-2026-12-04'
budget=types.ModuleType('budget');exec(compile((B/'stage-budget.py').read_bytes(),str(B/'stage-budget.py'),'exec'),budget.__dict__)
sha=lambda value:hashlib.sha256(value).hexdigest()
enc=lambda value:json.dumps(value,sort_keys=True,separators=(',',':')).encode()+b'\n'
def save(name,data):
 if not isinstance(data,bytes):data=enc(data)
 if len(data)>98304:raise ValueError('SEAL_FILE_CAP')
 budget.guard(len(data));fd=os.open(P/name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:
  at=0
  while at<len(data):
   n=os.write(fd,data[at:])
   if n<=0:raise OSError('ZERO_WRITE')
   at+=n
  os.fsync(fd)
  if os.pread(fd,len(data)+1,0)!=data:raise ValueError('SEAL_READBACK')
 finally:os.close(fd)
 fd=os.open(P,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
 try:os.fsync(fd)
 finally:os.close(fd)
def pin(path):
 s=path.stat();return dict(path=str(path),bytes=s.st_size,sha256=sha(path.read_bytes()))
budget.guard(98304)
tests=json.loads((P/'TEST-RESULTS.json').read_bytes());assert tests['passed']==56
for name,digest in tests['sourceHashes'].items():assert sha((B/name).read_bytes())==digest
unused=[]
for key in ['core','static']:
 for name in [key+'-'+n for n in ['caller.intent.json','caller.status.bin','caller.capture.bin','ingress.intent.json','ingress.status.bin','independent-review.json','execution-selection.json']]+['metadata-'+key,'metadata-'+key+'.intent.json']:
  path=P/name
  if os.path.lexists(path):raise ValueError('PRODUCTION_PATH_NOT_UNUSED')
  unused.append(str(path))
capture_summary=[]
for path in sorted((P/'synthetic-cli').glob('*/*capture.json')):
 x=json.loads(path.read_bytes());assert x['fixtureOnly'] and x['captureComplete'] and x['reaped'] and x['signalsSent']==0 and x['remoteRequests']==0
 out=json.loads(x['stdout']);capture_summary.append(dict(receipt=pin(path),exit=x['exit'],observedSeconds=x['seconds'],reaped=x['reaped'],captureComplete=x['captureComplete'],relaunchAllowed=out.get('relaunchAllowed'),code=out.get('code'),rejectingStep=out.get('rejectingStep'),nativeErrorFields='Only actual SDK/OS receipt fields; transport/storage denial cases elsewhere are injected. No compiler/native-Worker facts.'))
save('FINAL-QUALIFICATION.json',dict(selection='msg_fc15b90dc7e8',sourceOnly=True,passed=56,testReceipt=pin(P/'TEST-RESULTS.json'),SDKOriginalCaptureReceipts=capture_summary,productionPathsAbsent=unused,noRealHTTP=True,noCompilerResolverAPIWorker=True,priorSourcesUnchanged=pin(P/'PRESERVATION-READBACK.json'),firstBlockers=['Exact publisher descriptors/version/SRI and authenticated declaration/API/import compatibility for both selected direct packages remain missing in scoped selected evidence.','Native7 matcher/default/library/scoped declaration lookup contract remains unproved; inactive proposal requires independent source/policy/controller/read-observation and effect selection.'],noApprovalOrExecutionSelectionCreated=True))
save('SOURCE-DELTA.json',dict(newCandidate=str(B),priorBindingPlanReference=pin(R/'pmg-native-fixed-action-v25-2026-12-04/BINDING-PLAN.json'),before=dict(priorPacket='v25 accepted local inventory and binding plan, no combined metadata selection or native lookup execution',publicationHelperSHA256='68c0b4aa2d11fdf8045eab98d0dd1c0bbfc8e5d26fe0854ce83b31e0b4524775',appSources='Twelve v2 afterSHA256 identities rechecked, unchanged'),after=dict(composition='Two fixed per-package callers, keyed ingress/intent/store/review gates and exact response selector, sharing verified helper snapshots and distinct full effect reservations',publicationHelperUnchanged=True,store='New exclusive response-only store, no old in-process stdout/stderr allocation; response is durable before candidate selection',sourceBinding='Entry/caller/config/command/sourceMap/history/runtime/cwd and exact supplied/SDK child contract; helper snapshot execution only after binding',selector='Minimum metadata-eligible canonical nondeprecated stable inside observed major caret ranges; unsupported or ambiguous evidence holds; no API/TypeScript7 compatibility claim',compiler='Rehashed named pinned wrappers/API docs/native/library identities and the three directly declared option-enum files; inactive normal native CLI lookup proposal only'),newSourceHashes={p.name:sha(p.read_bytes()) for p in sorted(B.iterdir()) if p.is_file()},appOrOldEvidenceWrites=0,failedHistoricalSourcesAndControls='Retained, never replayed or overwritten',readOnlyMissingOldManifestObservation='Attempted read of v23/MANIFEST.json returned ENOENT; no alternate old parsing/control or modification was performed. v23 remains preserved by the accepted history chain and this stage writes only its own roots.'))
resources=budget.guard()
result=f'''PMG v26: inactive paired Express metadata preparation and native lookup proposal.

The exact Express5.0.6 saved manifest requires @types/express-serve-static-core ^5.0.0 and @types/serve-static ^2. Rechecked selected project/lock, three authenticated prepared pin manifests and the two named local link roots. No qualified version/publisher descriptor/SRI is established there. This is scoped missing evidence, not global package absence. No cache catalog/orphan, ancestor or Home sweep occurred.

METADATA-PAIR-PLAN.json couples both literal official registry URLs, two distinct original identities, SDK caller/child environment, full source/config/command/runtime/history pins, durable intent/store/capture and exact review/selection schemas. Each proposed GET has a separate full524288-byte reservation and hard262144-byte response cap. No production authority/intent/output path was created. Future exact-source review and per-original effect selection must precede either request. An oversized full metadata document or unsupported selector branch holds without a version-specific fallback request.

The selector ignores dist-tags, orders actual canonical nondeprecated stable in-range versions numerically, requires a publisher floor compatible numerically with selected7.0.2, an unambiguous declaration entry and supported direct/peer constraints, and stops on insufficient or ambiguous evidence. It does not guess that a range lower bound was published. Candidate metadata remains unqualified as actual declaration/API/native compatibility. Future authenticated Request/Response/core and serve-static API/import/manifest bytes and their real direct edges are separately required. Generated test examples are not package discoveries.

All56 final focused cases passed:28 selector cases,22 HTTP/store/cap/storage cases and6 private whole SDK/refusal cases. The two whole private caller paths also refused consumed restarts; four actual SDK ingress refusals recorded exact helper/authority/config/environment rejecting steps. Eight retained original SDK capture receipts have complete streams, direct reaping and no signals; real HTTP count0. HTTP/process-body fixtures are fake, owned filesystem receipts and SDK caller processes are real, and storage fault outcomes are injected. There was no native compiler/Worker execution, no old successful suite rerun and no claim of kernel confinement or power-loss durability. The original test tool display was truncated; retained final-source results and original SDK captures were inspected without rerunning.

Local native TypeScript7.0.2/git2bd066d87f5bafd315be9f40889d0a60b9e58e0b evidence authenticates wrapper delegation, native executable a82f731365ad69d5c4c15f5e18fba4584bf3b7b839960172a76c3462b5114bf2 and named option/FS interfaces. It does not expose the matching native matcher/default or lib/scoped resolver implementation. Node24.19.2 root index references literal esnext.float16; that literal library file is absent at the selected path, while es2025.float16 is physically present. No alias/substitution/forced branch is justified. Existing VFS misses explicitly fall back to host FS and are not adopted.

NATIVE-LOOKUP-PROPOSAL.json pins a minimal future direct vendor native CLI command, generated input/config bytes, real Node/undici roots, explicit environment/read/write/deadline/capture budget and expected observations. Source API/enum fields are not proof of CLI parsing or trace coverage. An authenticated supported controller/read-denial observation and independent effect selection are still missing; a generic native missing-file diagnostic cannot distinguish denied reads from absence. No probe files/output/runtime directories were materialized. Proposed1.5MiB is unallocated and preserves both metadata and old reserves in its sizing arithmetic.

Current before-seal counters: cumulative{resources['cumulative']}, source/report{resources['source']} of786432, free{resources['free']}. Full projected use including the entire preparation allowance, both future metadata reservations and every old held reserve is{resources['projectedWithWholePreparationAndBothEffects']} of67108864. At least32768 is left for independent root review plus seal/safety. RESOURCE-FINAL.json reports exact final predicted retained bytes and same-volume identities. Every hardlink pathname and file/directory symlink payload is counted. Aggregate monitoring is not a kernel quota. No cleanup, old-reserve reuse, package manager or shared-cache mutation occurred.

All17 v25 leaves,24 direct historical/recovered references, twelve app sources and the selected local physical contract identities matched. No earlier source/seal/control/receipt was changed or replayed. Old v9/v11 refusals, consumed GETs/Worker case, v13/v16 diagnostics,69-case app evidence and native EPERM remain separate. Strict semantics, actual native reply RPC, confinement/delegation/runtime/deployment/activation remain held. Home and Workboard are untouched. Rollback is to leave the preparation unused. Root returns on msg_fc15b90dc7e8.
'''
save('RESULT.md',result.encode())
roots={'source':B,'report':P};leaves=[]
for name,root in roots.items():
 for path in sorted(budget.paths(root)):
  s=path.lstat();link=stat.S_ISLNK(s.st_mode);data=os.readlink(path).encode() if link else path.read_bytes();leaves.append(dict(root=name,path=str(path.relative_to(root)),kind='symlink' if link else 'regular',bytes=len(data),sha256=sha(data)))
allroots=[R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,27)]+[W/'.pmg-review',R/'pmg-sdk-environment-original-probe-2026-12-04']
standalone=sorted(R.glob('pmg-v*-*review-2026-12-04.*'))
assert all(p.is_file() and not p.is_symlink() for p in standalone)
allpaths=[p for root in allroots for p in budget.paths(root)]+standalone
devices={str(p):p.stat().st_dev for p in [W,P,B]};assert len(set(devices.values()))==1
sizes=[p.lstat().st_size for p in allpaths]
before=budget.guard();predicted_manifest_size=0;predicted_resource_size=0
for iteration in range(5):
 final=dict(before,observedBeforeFinalTwoSealFiles=True,sameVolumeDevices=devices,countedRoots=[str(p) for p in allroots],standaloneReviews=[pin(p) for p in standalone],countedPathsBeforeFinalTwo=len(allpaths),largestRetainedFile=max(sizes),eachHardlinkPathAndSymlinkPayloadCounted=True,metadataEffectsStillAbsent=True,rootReviewAllowanceRemainingAtLeast=32768,HomeReserve=4234285268,margin=1073741824,launchFloor=5375135956,monitoredNotKernelQuota=True,finalResourceBytes=predicted_resource_size,finalManifestBytes=predicted_manifest_size,predictedRetainedAfterSeal=before['cumulative']+predicted_resource_size+predicted_manifest_size,predictedOwnAfterSeal=before['own']+predicted_resource_size+predicted_manifest_size,predictedPreparationRemainingAfterSeal=786432-before['source']-predicted_resource_size-predicted_manifest_size)
 resource_bytes=enc(final)
 manifest=dict(task='task_35026574275a',dispatch='ctx_302daea85a98',selection='msg_fc15b90dc7e8',roots={k:str(v) for k,v in roots.items()},files=leaves+[dict(root='report',path='RESOURCE-FINAL.json',kind='regular',bytes=len(resource_bytes),sha256=sha(resource_bytes))],excludes=['MANIFEST.json itself','Future independent root review/effect authority/output; not created'],rootReviewAllowance=32768,sourcePreparationCeiling=786432,futureMetadataReservationEach=524288,testsPassed=56,noEffectSelected=True)
 manifest_bytes=enc(manifest)
 if (len(resource_bytes),len(manifest_bytes))==(predicted_resource_size,predicted_manifest_size):break
 predicted_resource_size=len(resource_bytes);predicted_manifest_size=len(manifest_bytes)
else:raise ValueError('SEAL_SIZE_NOT_STABLE')
assert final['predictedPreparationRemainingAfterSeal']>=32768+32768
save('RESOURCE-FINAL.json',resource_bytes);save('MANIFEST.json',manifest_bytes)
after=budget.guard();assert after['cumulative']==final['predictedRetainedAfterSeal'] and after['own']==final['predictedOwnAfterSeal']
for row in manifest['files']:
 path=roots[row['root']]/row['path'];data=os.readlink(path).encode() if row['kind']=='symlink' else path.read_bytes();assert len(data)==row['bytes'] and sha(data)==row['sha256']
print(json.dumps(dict(manifestSHA256=sha(manifest_bytes),manifestEntries=len(manifest['files']),allEntriesRechecked=True,testsPassed=56,actualHTTP=0,actualEffects=after['actualEffects'],resources=after,report=str(P/'RESULT.md'))))
