import difflib
import importlib.util
import json
import os
from pathlib import Path
import subprocess

spec = importlib.util.spec_from_file_location('controller', '.pmg-review/v5/controller.py')
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
assert c.free() >= c.LAUNCH_FREE
c.budget(1024 * 1024)
root = c.ROOT
v4 = root.parent / 'pmg-native-fixed-action-v4-2026-12-04'
v3 = root.parent / 'pmg-native-fixed-action-v3-2026-12-04'
v2 = root.parent / 'pmg-native-fixed-action-correction-2026-12-04'
save = lambda name, value: c.save_new(root / name, value)

prior = json.loads((root / 'retained-before.json').read_text())
assert all(c.sha(p) == digest for p, digest in prior.items())
v4_manifest = json.loads((v4 / 'MANIFEST.json').read_text())
assert c.sha(v4 / 'MANIFEST.json') == '1699214a8738d3fd7b137d14e302fc754796fe547001401e81f9ea8766e1b106'
assert all(c.sha(p) == entry['sha256'] for p, entry in v4_manifest['files'].items())
cache_pins = json.loads((v3 / 'cache-pins-before.json').read_text())['files']
cache_pins.update(json.loads((v3 / 'additional-cache-pins-2-00.json').read_text()))
assert all(c.sha(p) == digest for p, digest in cache_pins.items())
source = json.loads((v2 / 'source-manifest.json').read_text())
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip() == source['base']
source_rows = []
for entry in source['files']:
    digest = c.sha(entry['path'])
    assert digest == entry['afterSHA256']
    source_rows.append({'path': entry['path'], 'beforeSHA256': digest, 'afterSHA256': digest,
                        'exactPriorSourceManifest': str(v2 / 'source-manifest.json')})
save('source-identities.json', {'base': source['base'], 'files': source_rows,
    'fullPatchSHA256': source['fullPatchSHA256'], 'sourceDeltaFromV4': [],
    'upstreamCompositionApplied': False, 'strictSemanticAttempts': 0,
    'baselineCandidateBuildHashDiagnostics': 'Preserved unchanged; no baseline repair or exclusion.'})
save('pmg-source-delta.patch', b'')
before = Path('.pmg-review/v4/controller.py')
after = Path('.pmg-review/v5/controller.py')
save('controller-before.py', before.read_bytes())
save('controller-after.py', after.read_bytes())
save('controller.patch', ''.join(difflib.unified_diff(before.read_text().splitlines(keepends=True),
    after.read_text().splitlines(keepends=True), fromfile='v4/controller.py', tofile='v5/controller.py')).encode())
save('telemetry-source.py', Path('.pmg-review/v5/budget-telemetry.py').read_bytes())
save('telemetry-controls.py', Path('.pmg-review/v5/check-budget-telemetry.py').read_bytes())

paths = json.loads(Path('.pmg-review/paths.json').read_text())
vitest = Path(paths['vitest'])
vite = Path(paths['vite'])
native_sources = [
    'src/main/runtime/rpc/methods/orchestration/messaging/reply-method.ts',
    'src/main/runtime/rpc/methods/orchestration/messaging/reply-access.ts',
    'src/main/runtime/rpc/methods/orchestration/messaging/reply-follow-up.ts',
    'src/main/runtime/rpc/orchestration/callers/orchestration-session-caller.ts',
    'src/main/runtime/rpc/orchestration/callers/session.test-fixture.ts',
    'src/main/runtime/rpc/orchestration/mutations/orchestration-mutation-executor.ts',
    'src/main/runtime/orchestration/db/orchestration-db.ts',
    'src/main/runtime/orchestration/db/lifecycle-write-transaction-runner.ts',
    'src/main/runtime/agent-session/records/agent-session-record-store.ts',
    'src/main/runtime/agent-session/records/agent-session-record-store-test-harness.ts',
    'src/main/native-chat/agent-session-journal/database/journal-sql-database.ts',
    'src/main/native-chat/agent-session-journal/database/journal-host-database.ts',
    'src/main/native-chat/agent-session-journal/journal-sql-owner.ts',
    'src/main/native-chat/agent-session-journal/journal-sql-reader-pool.ts',
    'src/main/native-chat/agent-session-journal/journal-sql-worker-entry.ts',
    'src/main/native-chat/agent-session-journal/journal-sql-reader-entry.ts',
    'src/main/native-chat/agent-session-journal/journal-sql-worker-bundle.test-fixture.ts',
    'src/main/native-chat/agent-session-wire/host/structured-agent-session-host.ts',
    'src/main/native-chat/agent-session-wire/host/structured-agent-session-registry.ts',
    'src/main/worker-threads/worker-thread-entry-path.ts',
    'src/main/worker-threads/worker-thread-spawn.ts',
    'src/main/bots/bot-session-tabs.ts',
    'src/main/runtime/rpc/methods/orchestration/federation/sending-bot-turn.test-fixture.ts',
    'config/scripts/workspace/source-exports/workspace-source-exports.mjs',
    'src/packages/process-host/package.json',
    '.pmg-review/v4/rpc-transaction.test.ts',
    '.pmg-review/v4/rpc-vitest-no-cache.config.mjs',
    '.pmg-review/v4/rpc-vitest-source-exports.config.mjs',
    '.pmg-review/v4/run-rpc-source-exports-child.cjs'
]
runtime_inputs = [vitest / 'vitest.mjs', vitest / 'package.json',
    vitest / 'dist/chunks/cli-api.COfZo8lK.js', vitest / 'dist/chunks/index.Di8au7q4.js',
    vite / 'package.json', vite / 'dist/node/chunks/node.js', Path('/usr/local/bin/node')]
pins = {str(Path(p).resolve()): c.sha(p) for p in [*native_sources, *runtime_inputs]}
missing = [Path('src/main/native-chat/agent-session-journal') / name for name in
           ['journal-sql-worker-entry.js', 'journal-sql-reader-entry.js']]
missing += [Path('out/main') / name for name in ['journal-sql-worker-entry.js', 'journal-sql-reader-entry.js']]
assert not any(p.exists() for p in missing)
save('rpc-static-preflight.json', {
    'inputPins': pins, 'inspectionOnly': True, 'newActualRpcLaunches': 0,
    'priorThreeActualRpcAttempts': 'Preserved unchanged in v4; prior isolated DB effects remain unknown where unproved.',
    'entry': 'ORCHESTRATION_REPLY_METHOD -> checked actual replyAccess -> runLifecycleWriteTransaction -> insertMessage + markAsRead -> native receipt before downstream arrival nudge',
    'actorRoute': 'resolveOrchestrationSessionCaller -> readActingSessionRecord -> installed native structured host/store; botOfSession -> actual getConversation location + bot catalog',
    'selectedOwnerRequirement': 'Real selected-session and wrong same-bot session records from the isolated native store, with caller resolved by the real entry resolver; request text cannot supply attestation.',
    'missingNativeWorkerInputs': [{'path': str(p.resolve()), 'present': p.exists()} for p in missing],
    'supportedFixtureDependency': 'openTestAgentSessionRecordStore opens JournalSqlDatabase; the supported journal-sql-worker-bundle.test-fixture builds the two worker entries with esbuild beforeAll. No existing revision-bound JS worker pair was found at the selected default/source or own out/main paths.',
    'whyNotReplacementFixture': 'The existing session caller/bot-mail fixtures replace getConversation/getRecord with a Map and mock ensureStructuredAgentSessionHost/bot-list or terminal methods; this exceeds nudge-only mocking and would not prove native identity/storage.',
    'buildDisposition': 'No worker fixture compilation/build or new loader/import route selected or performed; no use of installed/Home workers.',
    'runnerConfigurationFindings': {
        'versions': {'node': '24.14.1', 'vitest': '5.1.0', 'vite': '8.3.6'},
        'v4CacheDisabled': {'test.fsModuleCache': False, 'test.cache': False},
        'actualSourceExportsResolver': 'createWorkspaceSourceResolver from selected checkout; @orca/process-host exports orca-source TS, while default dist JS is absent.',
        'filesystemModuleCache': 'Pinned Vitest ensureCacheIntegrity returns early when fsModuleCache false; its default enabled path uses workspace-root .vitest-cache/lock hashing.',
        'otherWritePaths': 'Pinned Vite still defaults configLoader to bundle and writes bundled config into .vite-temp; optimizer has its own write paths. These static findings do not identify the transient v4 offending output.',
        'materialCandidateOnly': 'Native .mjs configLoader and explicit disabled module/optimizer/code caches plus a finite child-write allowlist could narrow writes, but no such selected-owner fixture or bounded native state route is qualified here.'
    },
    'resourceGate': {
        'passes': False, 'retainedNow': c.usage()[0], 'remainingTo64MiB': c.OUTPUT_CAP - c.usage()[0],
        'reason': 'Corrected telemetry makes a future sampled stop observable or explicitly unknown; it does not bound the full runtime/session fixture output before launch. Prior peak cannot be reconstructed. No conservative full-fixture write bound has passed.',
        'boundedRemedyForReview': 'Select exactly two revision-pinned worker artifacts/fixture preparation, then qualify a native-state fixture with only a finite writable file set and smaller enforced per-file limits whose sum plus <=1MiB stream, telemetry and report headroom fits the measured remaining cumulative cap. Reject any preparation or route that exceeds those selected finite bounds; do not widen caps or use a fake identity store.',
        'proposalNotAuthorizationOrFitProof': True
    },
    'casesStillUnqualified': ['selected runtime bot/session attestation', 'wrong same-bot session refusal/HOLD',
        'linked reply_to and digest', 'wrong digest refusal/HOLD', 'commit/read mark',
        'original caller/request receipt replay without duplicate commit', 'rollback/refusal'],
    'readiness': 'HOLD before actual fixture effects; zero new actual RPC runs and no strict semantic attempt.'
})

entry = json.loads((root / 'entry.json').read_text())
current = c.measured()
before_roots = {row['root']: (row['dev'], row['inode']) for row in entry['roots']}
after_roots = {row['root']: (row['dev'], row['inode']) for row in current['roots']}
assert all(after_roots[name] == identity for name, identity in before_roots.items())
assert not current['duplicateIdentities'] and not current['scanUncertainty']
assert current['usedBytes'] < c.OUTPUT_CAP and current['largest']['bytes'] <= c.FILE_CAP
controls = json.loads((root / 'telemetry-controls-verdict.json').read_text())
assert controls['passed'] and len(controls['cases']) == 9
assert controls['controllerSHA256'] == c.sha('.pmg-review/v5/controller.py')
assert controls['telemetrySHA256'] == c.sha('.pmg-review/v5/budget-telemetry.py')
save('final-resource-and-preservation.json', {
    'snapshot': current, 'entryRootIdentities': before_roots,
    'priorCountingRootsUnchanged': True, 'duplicateExclusions': [],
    'sameCumulativeCapBytes': c.OUTPUT_CAP, 'perFileCapBytes': c.FILE_CAP, 'streamCapBytes': c.STREAM_CAP,
    'homeReserveBytes': 4234285268, 'marginBytes': 1073741824,
    'launchThresholdBytes': c.LAUNCH_FREE, 'stopFloorBytes': c.STOP_FREE,
    'preEffectTelemetryBytesEach': 32768,
    'priorRetainedHashesVerified': len(prior), 'v4ManifestFilesVerified': len(v4_manifest['files']),
    'cacheInputHashesVerified': len(cache_pins), 'sourceHashesPreserved': len(source_rows),
    'unchanged69AndNineOldCasesRerun': False,
    'priorRpcAttemptRerun': False, 'cleanupPerformed': False,
    'explicitTransientControl': 'Only the task-requested 5120-byte synthetic disappearing fixture was unlinked after durable observation; no evidence, cache or other output was purged.',
    'limits': 'Logical-byte/root monitoring is not a kernel quota; transient mutations between samples may be missed. APFS overwrite durability is not guaranteed after capacity failure. Unknown always holds.'
})
save('RESULT.md', b'''PMG remains inactive. This v5 successor qualifies the budget-stop telemetry correction and records exact independent RPC/type-input blockers; it is not a semantic, native RPC or runtime gate.

The immutable v1-v4 packets, all twelve PMG source hashes, prior 69-case/nine-control evidence, raw v4 attempts and missing-counter defect are unchanged. Base remains 010d60b4e557381473bb7667f1f8d689e183b1ba; no upstream composition or PMG source/test patch was applied. The source delta is empty. The separately hashed v5 controller/telemetry/control sources are the actual correction.

The counting roots include every v1-v4 packet, this successor and the entire PMG review scratch tree. Their old directory identities match and no duplicate regular-file identity was proved, so no output was excluded. Caps remain 64 MiB cumulative, 8 MiB per file, 1 MiB retained streams, Home reserve 4,234,285,268 bytes plus 1 GiB margin, launch threshold 5,375,135,956 bytes and floor 5,308,027,092 bytes. Actual snapshots and remaining headroom are in final-resource-and-preservation.json. No cleanup or cap change was performed.

Before child effects, the controller persists its immutable attempt/input identity and fully writes/fsyncs two fixed 16 KiB telemetry slots. A budget stop latches exact sampled used/largest/extra/root/path/identity/free/cap counters; stream stops retain seen/retained/cap counters. Slots bind attempt UUID and input hash with a checksum and generation. If overwrite/fsync fails, is torn or cannot be read, the pre-effect intent/initial unknown record prohibits relaunch; no successful new allocation below the protected floor is required for that conservative recovery. Preallocation does not guarantee APFS copy-on-write persistence. The old absent/failed receipts are preserved.

Nine new controls passed: real fixture scans under explicitly lowered synthetic thresholds for capacity, cumulative output, per-file size, prospective extra output and a disappearing 5120-byte file; injected telemetry write failure; actual owned-child retirement under synthetic capacity stop with successful telemetry; the same retirement with telemetry failure/unknown recovery; and capped real stream flood with precise telemetry. Healthy-driver observations are labelled separately from controller terminal proof. Only the specifically requested synthetic disappearing file was unlinked. Native incarnation/ancestry checks and per-process signalling remain intact; sampled discovery is not kernel descendant containment and monitoring is not a kernel aggregate quota. No accepted old cases were rerun.

No new actual RPC launch occurred. Static inspection pinned the real cached runner, cache-disabled config, source-export resolver, actual reply handler/mutation executor/SQLite and native session identity route. Selected-owner proof requires a real AgentSessionRecordStore opened on its own JournalSqlDatabase; its supported fixture builds two worker JavaScript entries with esbuild. The two selected default source and own out/main worker entries are absent. Existing lightweight session/bot fixtures use Map-backed identity readers and other mocks, so they cannot substitute under the nudge-only requirement. No new build/loader/import route or installed/Home artifact was selected.

The resource launch gate also remains held: explicit fsModuleCache/cache false disables one known runner cache path, while Vite's bundle config loader and optimizer have separate write paths. Their static presence does not reconstruct v4's lost offending counters or establish a conservative selected-owner fixture write bound. The new telemetry would capture a future sampled stop or preserve unknown, but it is not permission to repeat the old invocation. rpc-static-preflight.json names the exact missing worker inputs, unqualified selected-owner cases and a bounded finite-artifact/native-write-set remedy for review. No passing handler/transaction, owner attestation, replay, rollback, digest or read-mark result is claimed.

The additional read-only Express metadata check follows msg_674a0480db96 answering msg_0553028fe6af, delivered in msg_e2104198f253. The final minimal manifest records own lock integrity entries, exact physical roots/hashes, pinned prepared input candidates and published posthog-node 5.52.5's @types/express ^5.0.6 range. No resolved @types/express lock version or qualified package/declarations exist in inspected authorized inputs; cached express 5.3.0 has no declarations. Inspection stops at that first required missing edge. A one-document <=64 KiB publisher metadata proposal for candidate 5.0.6 is explicitly not a lock version, compatibility proof, acquisition or archive authorization. No aliases/configs were changed for this metadata step, no declaration was imported, and no network or materialization occurred. Both metadata script failures and corrected outcomes are retained.

Strict semantic attempt count remains zero; no skipLibCheck/noCheck/noResolve waiver or baseline candidateBuildHash repair was used. No operational provider/auth/model/mail/recipient/service, live DB/job, customer/Task write, schedule/grant, app build/install, source publication or Home action occurred. Native delegation/scheduler/first-delivery/OS and credential confinement, runtime artifact and rollback remain later gates. Rollback concerns unused v5 scratch/review additions only under a separately reviewed future instruction; frozen evidence and shared inputs must not be removed automatically.
''')
manifest = {}
for directory in [root, Path('.pmg-review/v5').resolve()]:
    for path in sorted(directory.rglob('*')):
        if path.is_file() and not path.is_symlink():
            manifest[str(path)] = {'sha256': c.sha(path), 'bytes': path.stat().st_size}
save('MANIFEST.json', {'files': manifest, 'excludesSelf': True, 'preservedReferences': prior})
print(json.dumps({'packet': str(root), 'manifestSHA256': c.sha(root / 'MANIFEST.json'),
                  'resultSHA256': c.sha(root / 'RESULT.md'),
                  'expressManifestSHA256': c.sha(root / 'express-type-metadata-manifest-final.json'),
                  'controls': 9, 'newRpcLaunches': 0, 'strictAttempts': 0,
                  'retainedBytes': c.usage()[0], 'freeBytes': c.free()}))
