import difflib,hashlib,importlib.util,json,os,stat
from pathlib import Path
B=Path(__file__).resolve().parent
W=B.parent.parent
R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews')
P=R/'pmg-native-fixed-action-v14-2026-12-04'
spec=importlib.util.spec_from_file_location('snapshots',B/'load-snapshots.py')
loader=importlib.util.module_from_spec(spec);spec.loader.exec_module(loader)
modules=loader.load()
def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for data in iter(lambda:f.read(65536),b''):h.update(data)
    return h.hexdigest()
def save(name,value):
    data=(json.dumps(value,sort_keys=True,indent=2)+'\n').encode() if not isinstance(value,str) else value.encode()
    assert len(data)<=131072
    modules['recorder'].resource_guard(len(data)+131072)
    fd=os.open(P/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        done=0
        while done<len(data):done+=os.write(fd,data[done:])
        os.fsync(fd)
    finally:os.close(fd)
    d=os.open(P,os.O_RDONLY|os.O_NOFOLLOW)
    try:os.fsync(d)
    finally:os.close(d)
def identity(path):
    real=Path(path).resolve(strict=True);info=real.lstat()
    assert stat.S_ISREG(info.st_mode)
    return dict(path=str(path),realPath=str(real),device=info.st_dev,inode=info.st_ino,bytes=info.st_size,sha256=digest(real))
pre=json.loads((P/'preservation-before.json').read_bytes())
changed=[row['path'] for row in pre if not Path(row['path']).is_file() or Path(row['path']).stat().st_size!=row['bytes'] or digest(row['path'])!=row['sha256']]
assert not changed,changed
app=json.loads((R/'pmg-native-fixed-action-correction-2026-12-04/source-manifest.json').read_bytes())
assert all(digest(W/row['path'])==row['afterSHA256'] for row in app['files'])
old_proposal=R/'pmg-native-fixed-action-v13-2026-12-04/next-primitive-proposal.json'
assert digest(old_proposal)=='15ae82a4ce5dbe9b7caa6f5c108cca1140b10315fe2d1138f28e75c0ccbefe8c'
actual=json.loads((P/'metadata-actual/http-terminal.json').read_bytes())
assert actual==json.loads((P/'metadata-actual-tool.stdout.json').read_bytes())
assert actual['state']=='publisher-metadata-candidate-only' and actual['requests']==1
raw=P/'metadata-actual/response.json'
assert raw.stat().st_size==actual['measured']['observedBytes']==62836
assert digest(raw)==actual['measured']['observedSHA256']
config,config_hash=modules['caller'].configuration()
assert not (P/'future-worker-actual').exists() and not(P/'future-worker-actual.intent.json').exists()
assert not(B/'independent-review.json').exists()
assert not Path(config['environment']['HOME']).exists() and not Path(config['environment']['TMPDIR']).exists()
assert not Path(config['writes']['unchangedAllowedButUnusedLiteral']).exists()
saved_entry=json.loads((P/'metadata-executed-ENTRY-PINS.json').read_bytes())
saved_source=json.loads((P/'metadata-executed-SOURCE-PINS.json').read_bytes())
for name,sha in saved_source.items():
    file=P/'metadata-executed-worker-controller.py' if name=='worker-controller.py' else B/name
    assert digest(file)==sha,(name,'executed metadata helper source absent')
assert digest(P/'metadata-executed-ENTRY-PINS.json')==json.loads((P/'metadata-actual-preflight.json').read_bytes())['entryPinsSHA256']
for name in ['METADATA-SELECTION.json','load-snapshots.py']:
    assert digest(B/name)==saved_entry[name]
cache=json.loads((P/'local-metadata.json').read_bytes())['cache']
assert digest(cache['path'])==cache['sha256']
save('preservation-after.json',dict(priorCount=len(pre),priorManifestSHA256=digest(P/'preservation-before.json'),allHashesAndLengthsUnchanged=True,changed=[],appBase=app['base'],appSources=len(app['files']),appSourcesUnchanged=True,cacheIndexUnchanged=True,noCacheSidecars=not any(Path(cache['path']+suffix).exists() for suffix in ['-wal','-shm','-journal']),futureWorkerMarkersAbsent=True,priorRefusalsAndConsumedControlPreserved=True))
runtime_paths=[Path('/usr/local/bin/node'),Path('/Library/Developer/CommandLineTools/usr/bin/python3'),Path('/private/etc/ssl/cert.pem'),Path(cache['path']),W/'pnpm-lock.yaml',Path(config['profile'])]
runtime_paths += [Path(path) for path in json.loads(old_proposal.read_bytes())['sourcePins'] if not path.startswith(str(W/'.pmg-review'))]
save('physical-input-pins.json',[identity(path) for path in dict.fromkeys(runtime_paths)])
save('candidate.json',dict(candidate=actual['candidate'],response=identity(raw),localEvidenceSHA256=digest(P/'local-metadata.json'),publisherEvidence='one TLS-authenticated official npm package metadata response, no archive',observedAPI=['bodyParser.json','bodyParser.raw','bodyParser.text','bodyParser.urlencoded'],runtimeContext=dict(express='5.3.0',runtimeBodyParserRange='^2.3.0',expressDeclaration='5.0.6',expressDeclarationBodyParserRange='*',typescript='7.0.2',node='24.14.1',nodeTypes='24.19.2'),rationale='2.2.0 is the earliest stable declaration major 2 actually present in the one response; observed runtime major 2 and four Express declaration members motivate only a candidate, never an asserted runtime/declaration version equivalence. No project lock-selected declaration version exists. Publisher typeScriptVersion 5.6 is a package claim, not this compiler verdict.',smallestRemainingInput=dict(package='@types/body-parser',version='2.2.0',tarball=actual['candidate']['dist']['tarball'],integrity=actual['candidate']['dist']['integrity'],publisherFileCount=5,publisherUnpackedSize=9546,firstNeededContent='actual index.d.ts and package manifest, including exported four members/signatures and declaration import edges',inactiveProposal='Separately reviewed exact archive selection with finite compressed/outer ceilings; no request or materialization is selected here. Publisher unpacked size does not prove wire size or parser acceptance.'),unproved=['actual four API exports and signature compatibility','exact @types/connect dependency and imported API/version compatibility','@types/node wildcard branch compatibility with pinned 24.19.2','actual candidate archive identity/format/admission','full TS7.0.2 Express5/posthog5.52.5 declaration closure and strict semantics'],noArchiveRequest=True,noImportsAliasesResolutionOrCompiler=True))
test_rows=[]
for filename,source,scope in [('metadata-tests.stdout.json','test-metadata.py','25 fake HTTP/schema/failure controls; real private response/receipt publication with fake opener; metadata functions unchanged after test'),('controller-final-tests.stdout.jsonl','test-controller.py','11 final-source fake process/clock/pipe controls; one real owned receipt filesystem and injected fsync failure; no native executor'),('worker-final-tests.stdout.json','test-worker.cjs','9 final-source fake Worker/clock/EventEmitter controls; nativeFactory not called')]:
    result=json.loads((P/filename).read_text().splitlines()[-1]);assert all(row['passed'] for row in result['cases'])
    test_rows.append(dict(source=identity(B/source),receipt=identity(P/filename),count=result['count'],scope=scope,exitCode=0))
save('tests-and-commands.json',dict(final=test_rows,totalFocusedCases=45,environment={'PATH':'/usr/bin:/bin','LANG':'C'},cwd=str(W),commands=[['/Library/Developer/CommandLineTools/usr/bin/python3','-I','-B',str(B/'test-metadata.py')],['/usr/local/bin/node',str(B/'test-worker.cjs')],['/Library/Developer/CommandLineTools/usr/bin/python3','-I','-B',str(B/'test-controller.py')]],failedIteration=dict(stdout='controller-tests.stdout.json',stderr='controller-tests.stderr',exitCode=1,cause='Duplicate state/relaunchAllowed keys in caller intent plus recorder defaults raised TypeError after durable immutable parent claim and before fake executor.',source='failed-iteration-worker-caller.py',oldPath='worker-fixtures/owned',oldState='unknown and never reused'),otherRetained='initial 8 Worker successes and corrected 10 controller successes retained; final new checks cover synchronous terminate failure and v13 32KiB parent-event bound',actualWorkerThreadCalls=0,actualNativeFixtureCalls=0,actualSignals=0,actualMetadataRequests=1))
before=B.parent/'closed-parser-publication-v13-2026-12-04'
pairs=[(before/'directory-publication.py',B/'directory-publication.py'),(before/'caller-successor.py',B/'durable-recorder.py'),(before/'inactive-worker-observer.cjs',B/'worker-core.cjs'),(before/'inactive-worker-child.cjs',B/'worker-child.cjs'),(P/'failed-iteration-worker-caller.py',B/'worker-caller.py'),(P/'metadata-executed-worker-controller.py',B/'worker-controller.py')]
delta=[];maps=[]
for old,new in pairs:
    if not old.exists():continue
    maps.append(dict(before=identity(old),after=identity(new)))
    delta.extend(difflib.unified_diff(old.read_text().splitlines(True),new.read_text().splitlines(True),fromfile=str(old),tofile=str(new)))
save('source-delta.patch',''.join(delta))
save('source-pre-post.json',dict(pairs=maps,newFiles=[identity(f) for f in sorted(B.iterdir()) if f.is_file()],executedMetadataSourceMap='metadata-executed-SOURCE-PINS.json',executedMetadataEntryMap='metadata-executed-ENTRY-PINS.json',metadataWireAndStoreUnchangedAfterActual=True,postActualOnlyWorkerCorrections='original Worker-handle synchronous terminate fault handling, stricter 32KiB parent-event observation ceiling inherited from v13, exact prospective write-set declaration; no second HTTP invocation'))
save('WORKER-INDEPENDENT-REVIEW-REQUEST.md',f'''Review only inactive Worker composition at {B}.

WORKER-CONFIG SHA256 {config_hash}. The exact worker, caller, controller, runtime and unchanged profile hashes are in that config, source-pre-post.json and physical-input-pins.json. Original v13 proposal SHA256 15ae82a4ce5dbe9b7caa6f5c108cca1140b10315fe2d1138f28e75c0ccbefe8c remains unchanged. No approval or future control journal was created.

The source uses injected process/pipe/clock boundaries and an injected Worker constructor. Actual Python/Node CLIs refuse, with no default native executor wired. The lazy nativeFactory is source only. An execution selection cannot run this current CLI; exact executable entry/GO loop and literal caller transport must first be completed and independently reviewed. No native execution is requested by this packet.

Prospective exact command/environment/cwd and finite write set are in WORKER-CONFIG.json. Its Node permissions reuse the exact v13 profile: network denied, file writes only the unchanged literal journal path (unused), private checkout/public-cache read boundary unchanged. The profile is not a kernel descendant quota or PMG confinement proof. Parent Python receipt writes are outside that Node policy and limited by owned publication plus explicit counters, not a kernel quota. Parent event observation is 32KiB; preallocated caller capture/status allocation <=176128 bytes; line4096/events20, observer8s/handle retirement3s/child self-expiry1s. Immutable claim plus pre-effect unknown and persisted W05/GO state precede fake launch/GO; any failure holds. Original Worker object terminate()/exit is used; thread ID is never an OS PID; no signal is present.

Final-source fake tests and real owned receipt fault results are in tests-and-commands.json. Native construction, Node events/timing/termination, OS enforcement, incarnation evidence, real Popen pipe adapter and native cleanup remain untested. The Python caller reaps only its original process handle on observed exit; a still-running or unverifiable process remains unknown, without claiming retirement. No retry or original claim reuse is permitted.

Journal fixture requires node:worker_threads.Worker(filename) and parentPort, unlike the earlier fork-first EPERM and v12 ordinary pipes. The pins identify its source. A separately selected file Worker case would test that thread primitive, not diagnose the earlier denied syscall, admit journal bundles/SQLite/RPC, prove send-ledger/SAB/native authority or activate PMG. Strict semantics, caller attestation, durable native scheduler/delegation, real filesystem/IPC/egress/credential isolation, packaging/rollback and runtime activation all remain held.

Rollback: leave unused inactive source and evidence in place. No installed or shared runtime state changed.
''')
resource=modules['recorder'].resource_guard(131072)
save('resource-after.json',dict(**resource,reserve=4234285268,margin=1073741824,threshold=5375135956,floor=5308027092,cumulativeCap=67108864,nativeHeadroom=8388608,successorCap=2097152,perFileCap=8388608,streamsCap=1048576,allPathsAndHardlinksCounted=True,duplicateCountingExemptions=[],cleanup=False,monitoringNotKernelQuota=True,reservationScope='Home fixed reserve and margin plus 8MiB PMG native headroom retained; independent Workboard artifacts not read or changed. Active external allocations remain represented by fresh same-volume available space, not an assertion of exclusive disk ownership.'))
save('RESULT.md',f'''One selected metadata response established candidate @types/body-parser@2.2.0; the inactive file Worker/caller/controller preparation has 20 final-source fake controls plus 25 unchanged metadata controls. No archive or native Worker/fixture was executed.

The official credentialless npm response was HTTP200, 62836 bytes, SHA256 {actual['measured']['observedSHA256']}. Its exclusive intent, raw JSON, two-slot status, durable terminal and tool exit0/capture are retained. This one request is consumed and cannot be retried. Exact selection, bootstrap source binding, trusted SDK/CA, headers, 15-second total and 10-second socket deadline, no redirect/proxy/retry and 262144-byte response cap are pinned. Metadata bytes are untrusted publisher data, never executed. Publisher candidate identity, URL/SRI and claims are in candidate.json. No package/declaration imports, alias changes, transitive requests, resolver or compiler followed.

The candidate is the earliest stable declaration 2.x actually published in that single response. Express5.0.6 declarations require bodyParser.json/raw/text/urlencoded; cached Express5.3.0 declares runtime body-parser^2.3.0. Metadata's TypeScript5.6 claim is below selected compiler7.0.2, but actual API/type/peer compatibility is unproved. Dependencies @types/connect* and @types/node* are recorded, not resolved. The exact candidate archive/declarations are the next missing input; no archive acquisition is authorized by this result.

Read-only local evidence covered selected lock/project metadata, retained authenticated Express declaration API statements and the immutable-mode public pnpm catalog for this package only. No catalogued @types/body-parser declaration version existed; runtime body-parser2.3.0/2.4.0 rows are not declaration candidates. No orphan-blob absence or full closure is claimed. The catalog hash/sidecars remain unchanged.

Worker tests use fake Worker/process/clock/pipe/signal-free handles and real newly owned filesystem receipts. The failed pre-launch duplicate-intent iteration and unknown parent claim remain preserved. The final inactive caller fixes that bug; original Worker-handle synchronous/rejected retirement failures hold, and the v13 32KiB parent event ceiling is retained. Exact future literal command/profile/environment/output names and source review gates are in WORKER-INDEPENDENT-REVIEW-REQUEST.md and WORKER-CONFIG.json. Actual CLIs refuse; no future approval, GO journal, HOME/TMP or allowed Node journal was materialized. Observed v12 ordinary pipes, v6 EPERM and all prior unknowns remain unchanged. No thread/IPC/SQLite/RPC or kernel-containment qualification is claimed.

All {len(pre)} prior file hashes/lengths and all twelve PMG app sources match entry. HEAD remains 010d60b4e557381473bb7667f1f8d689e183b1ba. No Home/Workboard inputs, packages, shared cache, installed app, operational records or schedules changed. Original v9/v11 HOLD and v13 diagnostic pass remain sealed. Metadata executed helper maps were preserved before later Worker-only source changes; current maps identify the inactive final composition separately.

At final pre-seal guard: free {resource['free']} bytes, cumulative {resource['cumulative']} bytes, successor {resource['successor']} bytes; Home4234285268 plus1GiB margin and8MiB native headroom stay reserved. Resource snapshots count every path/hardlink plus standalone reviews. Successor2MiB/cumulative64MiB/per-file8MiB/retained-stream1MiB bounds remain; bounded monitoring is not a kernel aggregate quota. Final manifest/readback records the additional small seal. No cleanup or allocation exemption occurred.

Root independent source review is next. Strict semantic closure remains held; unchanged candidateBuildHash baseline defect is not patched. Native RPC, delegation/scheduler durability, OS/credential isolation, runtime artifact/rollback and activation remain unqualified. This packet authorizes no runtime effect. Rollback is to leave this inactive successor unused.
''')
print(json.dumps(dict(readyForManifest=True,resources=modules['recorder'].resource_guard(65536))))
