import gzip
import importlib.util
import json
import os
from pathlib import Path
import subprocess

spec = importlib.util.spec_from_file_location('controller', '.pmg-review/v6/controller.py')
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
assert c.free() >= c.LAUNCH_FREE
c.budget(1024 * 1024)
root = c.ROOT
entry = json.loads((root / 'entry.json').read_text())
prior = json.loads((root / 'retained-before.json').read_text())
assert all(c.sha(p) == digest for p, digest in prior.items())
v5 = root.parent / 'pmg-native-fixed-action-v5-2026-12-04'
assert c.sha(v5 / 'MANIFEST.json') == 'e07e341966e83d4d2284e339ba12baa51d46cf5c53fa1aa7c49a597345dab138'
v5_manifest = json.loads((v5 / 'MANIFEST.json').read_text())
assert all(c.sha(p) == value['sha256'] for p, value in v5_manifest['files'].items())
v2 = root.parent / 'pmg-native-fixed-action-correction-2026-12-04'
sources = json.loads((v2 / 'source-manifest.json').read_text())
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip() == sources['base']
assert all(c.sha(value['path']) == value['afterSHA256'] for value in sources['files'])
save = lambda name, value: c.save_new(root / name, value)
save('source-identities.json', {'base': sources['base'], 'fullPmgPatchSHA256': sources['fullPatchSHA256'],
    'files': [{'path': value['path'], 'beforeSHA256': value['afterSHA256'], 'afterSHA256': c.sha(value['path'])} for value in sources['files']],
    'sourceDeltaFromV5': [], 'upstreamCompositionApplied': False, 'strictSemanticAttempts': 0})
save('pmg-source-delta.patch', b'')
for name in ['controller.py', 'budget-telemetry.py', 'pin-bundle-graphs.py', 'prepare-workers.cjs',
             'check-write-boundary.cjs', 'prepare-fixture.py']:
    save(name, (c.SCRATCH / name).read_bytes())
case = root / 'control-finite-write-boundary'
receipt = json.loads((case / 'receipt.json').read_text())
inputs = json.loads((case / 'inputs.json').read_text())
assert receipt['inputSHA256'] == c.sha(case / 'inputs.json')
assert receipt['attemptId'] == inputs['attemptId']
assert receipt['rootExit'] == 1 and receipt['exitAuthoritative'] and receipt['residual'] == {}
assert receipt['firstBudgetStop'] is None
diagnostics = (case / 'combined-stream.txt').read_text()
assert json.loads(diagnostics)['error'] == 'spawn EPERM'
graph_path = c.SCRATCH / 'bundle-inputs-final.json.gz'
graph = json.loads(gzip.decompress(graph_path.read_bytes()))
assert all(c.sha(p) == digest for p, digest in graph['pins'].items())
foreign = c.SCRATCH / 'boundary-state/foreign-write.bin'
positive = c.SCRATCH / 'boundary-state/owned-write.bin'
assert foreign.read_bytes() == b'source-free-foreign-fixture'
assert positive.read_bytes() == b'source-free-owned-write'
assert not (c.SCRATCH / 'boundary-state/unlisted-create.bin').exists()
assert not list((c.SCRATCH / 'bundles').iterdir())
node = Path('/usr/local/bin/node')
node_stat = node.stat()
save('node-identity-check.json', {'command': ['/usr/local/bin/node', '-e', 'source-free process identity JSON'],
    'observed': {'execPath': '/usr/local/bin/node', 'argv0': '/usr/local/bin/node', 'version': 'v24.14.1', 'arch': 'arm64', 'platform': 'darwin'},
    'dev': node_stat.st_dev, 'inode': node_stat.st_ino, 'sha256': c.sha(node),
    'matchesExecAllowlist': True,
    'historicalSpellingReadFailure': {'path': '/usr/local/bin/node24.14.1', 'error': 'FileNotFoundError: [Errno 2] No such file or directory',
        'meaning': 'Optional historical spelling is absent; the actual selected and hashed Node path matches. No alias substitution or permission added.'}})
save('preparation-driver-failure.json', {'exit': 1, 'stage': 'source-free boundary assertion before preparation',
    'exception': 'AssertionError: expected authoritative rootExit 0; observed rootExit 1',
    'controllerReceipt': receipt, 'combinedStream': diagnostics,
    'driverSHA256': c.sha(c.SCRATCH / 'prepare-fixture.py')})
save('boundary-verdict.json', {
    'qualified': False, 'attemptId': inputs['attemptId'], 'inputSHA256': c.sha(case / 'inputs.json'),
    'profileSHA256': c.sha(c.SCRATCH / 'boundary-control.sb'),
    'childSHA256': c.sha(c.SCRATCH / 'check-write-boundary.cjs'),
    'realPolicy': 'Existing no-network and ancestor/Home read-data denial plus deny writes except one literal owned file and deny process-exec except exact pinned Node/esbuild paths; inherited 2MiB RLIMIT_FSIZE.',
    'positiveOwnedWrite': {'bytes': positive.stat().st_size, 'sha256': c.sha(positive), 'contentMatch': True},
    'foreignFixture': {'bytes': foreign.stat().st_size, 'beforeAfterContentMatch': True, 'sha256': c.sha(foreign)},
    'unlistedFileAbsent': True,
    'partialControlLimit': 'The single emitted failure lacks individual completed-step errno fields. Ordered source plus owned/foreign file state supports partial write results, but it does not qualify the complete boundary.',
    'blockingOperation': 'Node child_process.fork setup for source-free owned anonymous IPC returned spawn EPERM.',
    'exactDeniedKernelSuboperation': 'Unknown; no OS audit receipt identifies whether exec, IPC descriptor setup or another restriction produced EPERM. Do not infer that a permission is safe or necessary.',
    'executableMismatchExcludedByObservedIdentity': True,
    'rootExit': receipt['rootExit'], 'exitAuthoritative': receipt['exitAuthoritative'],
    'trackedResidual': receipt['residual'], 'trackedOwned': receipt['owned'],
    'signals': receipt['signals'], 'streamBytes': receipt['retainedStreamBytes'],
    'stopBeforeBundleBuild': True, 'noPermissionRelaxationOrUnchangedRetry': True,
    'notKernelDescendantContainment': True
})
save('fixture-preparation-verdict.json', {
    'qualified': False, 'builderInvocations': 0, 'artifactFiles': [],
    'prePinnedInputFiles': len(graph['pins']), 'conservativeSourceModules': len(graph['sourceEdges']),
    'inputManifest': str(graph_path), 'inputManifestSHA256': c.sha(graph_path),
    'sourceGraphLimit': graph['graphLimit'],
    'currentEsbuildApiContract': {'writeFalse': True, 'outputFilesInMemory': True, 'metafileSupported': True,
        'mainJs': str(Path('node_modules/esbuild/lib/main.js').resolve()),
        'mainJsSHA256': c.sha('node_modules/esbuild/lib/main.js'),
        'typingSHA256': c.sha('node_modules/esbuild/lib/main.d.ts'),
        'nativeExecutable': graph['esbuildBinary'], 'nativeExecutableSHA256': c.sha(graph['esbuildBinary'])},
    'supportedExactSeam': {
        'buildFixture': 'src/main/native-chat/agent-session-journal/journal-sql-worker-bundle.test-fixture.ts',
        'buildOptions': {'bundle': True, 'platform': 'node', 'format': 'cjs', 'logLevel': 'silent'},
        'preparedChanges': {'write': False, 'metafile': True, 'onLoadHashVerification': True},
        'entries': graph['entryPoints'],
        'plannedOutputs': [str(c.SCRATCH / 'bundles' / name) for name in ['journal-sql-worker-entry.js', 'journal-sql-reader-entry.js']],
        'perArtifactCeiling': 2097152,
        'realDbBinding': 'JournalSqlDatabase.open(stateDirectory, {writerPath, readerPath, onMaintenanceError}); actual record-store location forwards the supported same path overrides.',
        'productionResolutionModified': False},
    'sourceAndPackageDataAcquired': False, 'buildOrStoreExecutionOccurred': False,
    'strictSemantics': 'Held on unchanged @types/express input; no acquisition, link/config change or compiler attempt.',
    'nativeRpcVerdict': 'Not launched; selected bot/session attestation, wrong same-bot session, reply_to/digest, wrong digest, commit/read mark, original caller/request replay and rollback/refusal remain unqualified.',
    'smallestRemainingControl': 'Establish the exact supported owned Node fork/IPC boundary while preserving finite writes, pinned executables, no-network and ancestor/Home read denial, then requalify a materially changed source-free control before any native worker/store/handler launch.',
    'boundedRemedy': 'Use the retained exact argv/profile/process/stream receipt to identify the denial; no speculative permissions, cap expansion, alternate scheduler/loader or Map identity mocks are selected.'
})
current = c.measured()
assert current['usedBytes'] - entry['retainedBytes'] < 2 * 1024 * 1024
assert current['usedBytes'] < c.OUTPUT_CAP and current['largest']['bytes'] <= c.FILE_CAP
save('capacity-and-preservation.json', {'snapshot': current, 'priorRetainedHashCount': len(prior),
    'allPriorHashesMatch': True, 'v5ManifestFilesVerified': len(v5_manifest['files']),
    'sourceHashesPreserved': len(sources['files']), 'inputPinsRehashed': len(graph['pins']),
    'preparationNewBytesBeforeFinalSmallSeal': current['usedBytes'] - entry['retainedBytes'],
    'preparationCeilingBytes': 8388608, 'perBundleCeilingBytes': 2097152,
    'cumulativeCapBytes': c.OUTPUT_CAP, 'perFileCapBytes': c.FILE_CAP, 'streamCapBytes': 1048576,
    'homeReserveBytes': 4234285268, 'marginBytes': 1073741824,
    'launchThresholdBytes': c.LAUNCH_FREE, 'floorBytes': c.STOP_FREE,
    'preparationBound': 'Two prospective artifact literals times enforced 2MiB file size plus the one control literal times 2MiB, with 2MiB reserved parent capture/evidence: <=8MiB; the process/IPC boundary failed before builder launch so preparation is not qualified.',
    'exclusions': [], 'cleanupPerformed': False, 'oldControlsOrTestsRerun': False,
    'networkAcquisitionPackageManagerSharedStoreHomeOrOperationalEffect': False})
save('RESULT.md', b'''PMG remains inactive. The v6 packet pins the exact local journal-worker fixture preparation and records a real source-free tooling-boundary blocker before any bundle, native store or RPC execution.

All v1-v5 packet/scratch hashes, the twelve PMG source hashes, old 69/nine cases, raw unknown/failed attempts and the original missing-counter defect are preserved. Base remains 010d60b4e557381473bb7667f1f8d689e183b1ba, source delta empty and upstream composition unapplied. Strict semantics remains held on the unchanged Express type input; no metadata acquisition, dependency materialization or compiler attempt occurred.

The actual supported fixture helper and JournalSqlDatabase/record-store slot accept explicit writerPath/readerPath overrides without changing production resolution. Esbuild 0.28.2's pinned JS/type/native files support write:false and in-memory outputFiles. The prepared builder retains the existing fixture's two entry points and bundle/node/cjs options, checks every loaded source hash and its actual output graph before writing exactly two artifacts, and refuses any output over 2 MiB. Preparation was not invoked, so no emitted artifact or exact compiler graph is claimed. The conservative pre-pin manifest contains 2,850 files across 922 source modules plus declared public package dependency bytes, not semantic validation. Three overlarge metadata serialization iterations are retained; deterministic compression preserves the full final graph within the chosen metadata bound.

The resource preflight counts every old and successor output, preserves the 64 MiB cumulative, 8 MiB file and 1 MiB stream limits, Home reserve 4,234,285,268 bytes plus 1 GiB margin, and proposed 8 MiB new preparation ceiling. The planned child write set is finite: one source-free control literal and two artifact literals, each constrained by inherited 2 MiB RLIMIT_FSIZE, with 2 MiB reserved for parent metadata/capture/evidence. New preparation outputs remain below that parent reserve. No duplicate exclusion, cleanup, alternative volume or cap expansion occurred. Monitoring alone is not a kernel quota.

The first new source-free boundary control ran under real sandbox no-network/ancestor-Home-read denial, finite literal-file writes and exact pinned Node/esbuild execution paths. It produced and fsynced the 23-byte owned file, left the 27-byte foreign fixture unchanged and left the unlisted file absent, then emitted hold with spawn EPERM during owned Node child_process.fork/anonymous IPC setup. The actual selected Node execPath matches the allowlist and its pinned inode/hash/version. The optional historical node24.14.1 filename is absent; it was not used as a substitute or prerequisite. Individual completed-step errno fields were not emitted, so only bounded partial write evidence is claimed. The precise denied kernel suboperation is unknown and no permission is guessed.

The authoritative controller receipt binds attempt ff18baa5-3ffe-47da-8903-c4446de31a7c to its exact input/profile/child/tool hashes, native process incarnation, 36-byte capped stream and observed root exit 1. There are no tracked residuals, signals or budget stops; this is not kernel descendant containment. The failed driver assertion and raw process stream remain retained. The boundary was not retried or loosened, and no esbuild service, journal worker, native store, actor resolver or handler launched afterward.

The smallest next prerequisite is to identify and qualify the exact supported owned Node fork/IPC control under the same finite-write/read/network requirements. The retained profile/argv/identity/stream receipt is the concrete review target; no speculative permission, fake loader/Map identity store or broadened route is selected. Once a materially corrected control passes, the already-pinned builder and real path overrides can be considered under fresh resource guards. No selected-owner attestation, wrong same-bot session, reply_to/digest, wrong digest, commit/read mark, caller/request replay or rollback result is claimed by this stage.

No provider/auth/mail/model/customer/Task, live DB/job/schedule, recipient contact, app build/package/install, source publication, runtime activation, recurrence or Home change occurred. The larger rollout remains a later qualified stage. Rollback concerns unused owned v6 preparation/review additions only under a future reviewed instruction; preserve all frozen evidence and shared inputs.
''')
manifest = {}
for directory in [root, c.SCRATCH]:
    for path in sorted(directory.rglob('*')):
        if path.is_file() and not path.is_symlink():
            manifest[str(path)] = {'sha256': c.sha(path), 'bytes': path.stat().st_size}
save('MANIFEST.json', {'files': manifest, 'excludesSelf': True, 'preservedReferences': prior})
print(json.dumps({'packet': str(root), 'manifestSHA256': c.sha(root / 'MANIFEST.json'),
    'resultSHA256': c.sha(root / 'RESULT.md'), 'files': len(manifest),
    'retainedBytes': c.usage()[0], 'newPreparationBytes': c.usage()[0] - entry['retainedBytes'],
    'freeBytes': c.free(), 'builderInvocations': 0, 'nativeRpcLaunches': 0}))
