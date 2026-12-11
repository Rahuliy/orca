import difflib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess

spec = importlib.util.spec_from_file_location('controller', '.pmg-review/v4/controller.py')
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
assert c.free() >= c.LAUNCH_FREE
c.budget(2 * 1024 * 1024)
root = c.ROOT
v3 = root.parent / 'pmg-native-fixed-action-v3-2026-12-04'
v2 = root.parent / 'pmg-native-fixed-action-correction-2026-12-04'
v1 = root.parent / 'pmg-native-fixed-action-2026-12-04'
sha = c.sha

def save(name, value):
    c.save_new(root / name, value)

retained = json.loads((root / 'retained-before.json').read_text())
retained_mismatches = [p for p, digest in retained.items() if sha(p) != digest]
assert not retained_mismatches
pins = json.loads((v3 / 'cache-pins-before.json').read_text())['files']
additional = json.loads((v3 / 'additional-cache-pins-2-00.json').read_text())
pins.update(additional)
cache_mismatches = [p for p, digest in pins.items() if sha(p) != digest]
assert not cache_mismatches
plan = json.loads((v3 / 'cache-selection-plan-2.json').read_text())
alias_mismatches = []
for name, target in plan['selectedRootAliases'].items():
    link = Path('node_modules') / name
    if not link.is_symlink() or link.resolve() != Path(target).resolve():
        alias_mismatches.append(name)
assert not alias_mismatches
source = json.loads((v2 / 'source-manifest.json').read_text())
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
assert head == source['base']
source_records = []
for entry in source['files']:
    p = Path(entry['path'])
    digest = sha(p)
    assert digest == entry['afterSHA256']
    destination = root / 'source-after' / p
    destination.parent.mkdir(parents=True, exist_ok=True)
    c.save_new(destination, p.read_bytes())
    source_records.append({**entry, 'v4BeforeSHA256': digest, 'v4AfterSHA256': digest})
save('source-identities.json', {
    'base': head, 'sourceFiles': source_records, 'sourceDeltaFromV2': [],
    'fullPatchSHA256': source['fullPatchSHA256'],
    'exactPatchReference': str(v2 / 'source-from-base.patch'),
    'upstreamCompositionApplied': False,
    'upstreamPrerequisite': '92dc2ea08c6a4e0f6189c75d5d8509bd58fdd679',
    'baselineCandidateBuildHashConflict': 'Preserved, not repaired or waived; original diagnostics remain in v1 and v2.'
})
save('source-delta-from-v2.patch', b'')
controller_before = Path('.pmg-review/v3/qualify-controller.py')
controller_after = Path('.pmg-review/v4/controller.py')
save('controller-before.py', controller_before.read_bytes())
save('controller-after.py', controller_after.read_bytes())
save('controller.patch', ''.join(difflib.unified_diff(
    controller_before.read_text().splitlines(keepends=True),
    controller_after.read_text().splitlines(keepends=True),
    fromfile='v3/qualify-controller.py', tofile='v4/controller.py'
)).encode())

cache = Path('/Users/rahuliyer/Library/pnpm/store/v11/links')
posthog = cache / '@/posthog-node/5.52.5/4515b730593e180bf40873df3ef7911a1f1842d064382bb82f1b92f7120f0182/node_modules/posthog-node'
express = cache / '@/express/5.3.0/111e276cc0f35d9613598bc7bb720eb86b54406663879da6ad972e7d2703feee/node_modules/express'
posthog_meta = json.loads((posthog / 'package.json').read_text())
express_meta = json.loads((express / 'package.json').read_text())
assert not (cache / '@types/express').exists()
assert posthog_meta['devDependencies']['@types/express'] == '^5.0.6'
assert not list(express.rglob('*.d.ts'))
resolution = json.loads(Path('.pmg-review/v4/resolution-only/result.json').read_text())
listed = json.loads(Path('.pmg-review/v4/resolution-only/file-list.json').read_text())
observed_pins = json.loads(Path('.pmg-review/v4/resolution-only/read-inputs.json').read_text())
allowed = (str(Path.cwd()) + '/', str(cache) + '/')
outside_loaded = [p for p in listed if not p.startswith(allowed)]
assert not outside_loaded
readset_mismatches = [p for p, digest in observed_pins.items() if sha(p) != digest]
assert not readset_mismatches
save('closure-verdict.json', {
    'completeClosure': False, 'strictSemanticAttemptCount': 0,
    'listFilesOnlyIsNotSemanticValidation': True,
    'resolutionResult': resolution,
    'loadedFiles': len(listed), 'loadedOutsideAuthorizedRoots': outside_loaded,
    'observedCandidatePinCount': len(observed_pins),
    'observedCandidatePinSHA256': sha('.pmg-review/v4/resolution-only/read-inputs.json'),
    'pinLimit': 'Pins come from compiler listing/trace parsing plus hash reads, not a complete OS successful-read audit; no complete input/read closure claim.',
    'missingNecessaryInput': {
        'importer': str(posthog / 'dist/extensions/express.d.ts'),
        'importerSHA256': sha(posthog / 'dist/extensions/express.d.ts'),
        'importContract': "import type { Request, Response } from 'express'",
        'packageManifest': str(posthog / 'package.json'),
        'packageManifestSHA256': sha(posthog / 'package.json'),
        'publishedDevDependency': '@types/express ^5.0.6',
        'authorizedCachePackageDirectory': str(cache / '@types/express'),
        'directoryAbsent': True,
        'expressRuntimeVersion': express_meta['version'],
        'expressRuntimeManifestSHA256': sha(express / 'package.json'),
        'expressRuntimeTypesFields': {k: express_meta.get(k) for k in ['types', 'typings', 'exports']},
        'expressRuntimeDeclarationFiles': [],
        'disposition': 'HOLD; no stubs, skipLibCheck waiver, downloads or dependency installation.'
    },
    'otherBranches': 'All unresolved branches retained in resolution result; Node builtins use ambient declarations, and SDK fallback alternatives are not automatically missing necessary inputs.',
    'compatibility': '54 aliases and 9770 additional file pins across 279 packages reconcile; package-name/patch choices are evidence, not a completed peer/type/semver proof.',
    'sourceAndCompilerPins': 'Actual config, direct compiler entry, native compiler libraries and loaded source/package candidates are hashed in the observed pin file; original public pins remain immutable.',
    'noSemanticSuccessClaim': True
})

rpc_cases = {}
for label in ['rpc-transaction-import-stage', 'rpc-transaction-cache-disabled', 'rpc-transaction-source-exports']:
    directory = root / ('control-' + label)
    receipt = json.loads((directory / 'receipt.json').read_text())
    rpc_cases[label] = {
        'receipt': receipt, 'receiptSHA256': sha(directory / 'receipt.json'),
        'diagnosticsSHA256': sha(directory / 'combined-stream.txt')
    }
save('rpc-verdict.json', {
    'actualReplyTransactionQualified': False,
    'successfulTransactionTests': 0,
    'testFixture': str(Path('.pmg-review/v4/rpc-transaction.test.ts').resolve()),
    'testFixtureSHA256': sha('.pmg-review/v4/rpc-transaction.test.ts'),
    'scope': 'Prepared actual ORCHESTRATION_REPLY_METHOD + actual native mutation executor and SQLite test; only downstream notifyMessageArrived mocked. No replacement persistence implementation or source-string assertion.',
    'cases': rpc_cases,
    'firstFailure': 'Vitest default filesystem module cache tried ancestor .pnpm/lock.yaml; tooling read deny returned EPERM. No ancestor lock bytes read.',
    'configurationCorrection': 'Explicit fsModuleCache:false and cache:false; subsequent source-export config used the actual checkout createWorkspaceSourceResolver, no built artifact or fake alias implementation.',
    'secondFailure': 'Actual @orca/process-host default dist entry unavailable; source exports were then selected via the existing native source resolver.',
    'terminalBlocker': 'Source-export run crossed the monitored output envelope: budget raised new v3 output budget exceeded, then positively owned descendants were SIGKILLed; root exit 1 observed and no tracked residual. No fourth run.',
    'resourceUncertainty': 'The monitor did not persist offending used/largest counters. Transient aggregate/per-file peak and cause cannot be reconstructed; final retained size below caps does not prove all instantaneous limits held. Aggregate monitoring is not a kernel quota.',
    'ownerAttestationBoundary': 'Positive exact selected-session/bot runtime resolution, wrong same-bot-session refusal, digest linkage and transaction/replay/read-mark/rollback remain unqualified. Prepared ordinary-mail transaction tests are not PMG owner proof and none passed.',
    'unknownEffectRule': 'No blind retry of this attempt. Its original durable intent and authoritative process terminal receipt remain retained; fixture DB effects are not inferred from helper evidence.',
    'operationalTransportInvoked': False
})

allocated = logical = files = 0
for directory, dirs, names in os.walk('.', followlinks=False):
    dirs[:] = [name for name in dirs if not Path(directory, name).is_symlink()]
    for name in names:
        p = Path(directory, name)
        st = p.lstat()
        logical += st.st_size
        allocated += st.st_blocks * 512
        files += 1
assert allocated <= 1610612736
save('preservation-and-capacity.json', {
    'retainedBeforeFileCount': len(retained), 'retainedMismatches': retained_mismatches,
    'frozenV1V2FileCount': sum(str(v1) + '/' in p or str(v2) + '/' in p for p in retained),
    'sourceHashesPreserved': len(source_records),
    'unchanged69CaseEvidenceRerun': False,
    'v3FinalControlsRerun': False,
    'publicInputFilesRehashed': len(pins), 'additionalInputFiles': len(additional),
    'additionalPackages': len(plan['packages']),
    'cacheMismatches': cache_mismatches, 'aliasCount': len(plan['selectedRootAliases']),
    'aliasMismatches': alias_mismatches,
    'observedCandidatePinMismatches': readset_mismatches,
    'v3AbsentFinalReceiptPreserved': not (v3 / 'CURRENT-STAGE-BLOCKER.json').exists(),
    'homeReserveBytes': 4234285268, 'marginBytes': 1073741824,
    'launchThresholdBytes': c.LAUNCH_FREE, 'stopFloorBytes': c.STOP_FREE,
    'cumulativeRetainedBytesBeforeFinalSmallReports': c.usage()[0],
    'largestRetainedFileBytes': c.usage()[1], 'cumulativeCapBytes': c.OUTPUT_CAP,
    'perFileCapBytes': c.FILE_CAP, 'retainedStreamCapBytes': c.STREAM_CAP,
    'freeBytes': c.free(), 'device': os.stat('.').st_dev,
    'checkoutAllocatedBytes': allocated, 'checkoutLogicalBytes': logical, 'checkoutFiles': files,
    'transientResourceQualification': 'Not established for final RPC run: guard stopped the attempt but did not retain offending counts; no cap enlargement or automatic cleanup.',
    'compilerAttemptsAfterResume': 0, 'cleanupsPerformed': 0,
    'noPackageManagerInstallSyncBuildOrSharedCacheWrite': True,
    'homeCheckoutUsed': False,
    'nativeActionActivated': False,
    'noOperationalSourceWindowRecipientSendScheduleGrantCustomerWriteOrAppInstall': True
})
save('RESULT.md', b'''PMG remains inactive. This successor packet contains a controller recovery correction and named qualification blockers; it is not a runtime/release gate.

The twelve PMG source hashes and base 010d60b4e557381473bb7667f1f8d689e183b1ba are unchanged from v2. The PMG source delta for this stage is empty; the upstream 92dc2ea prerequisite remains unapplied and the original candidateBuildHash failures remain sealed. The 69-case evidence and nine final v3 controller cases were preserved, not rerun. All prior packet/scratch hashes and 16,017 public-cache input hashes reconciled.

The corrected tooling controller fsyncs an immutable UUID-bound intent before spawn, forbids relaunch of an existing attempt directory, retains output/observed exit in memory when terminal persistence fails, and treats missing/malformed terminal evidence as unknown/HOLD. Four new source-free controls cover healthy completion, capacity failure before spawn, capacity failure after owned-process persistence and terminal ENOSPC; malformed terminal recovery and same-identity re-entry refusal also pass. Test-driver observations are labelled separately from durable controller terminal proof. No final allocation below the floor is required to preserve conservative unknown. Original EPERM/incarnation and all failed receipts remain sealed; sampled descendant discovery is not kernel containment.

The new resolution-only inspection loaded 12,466 files with no listed loaded ancestor/Home paths; 12,583 candidate inputs, actual compiler libraries and selected source/config are hashed. One ancestor MIME package metadata candidate was seen, not loaded source data. This parser-derived inventory is not a complete successful-read audit or semantic validation. Necessary published Express Request/Response declarations are absent: posthog-node 5.52.5's loaded express.d.ts imports express, its manifest specifies @types/express ^5.0.6, the authorized @types/express cache directory is absent, and cached express 5.3.0 has no types/declarations. All unresolved alternatives and incomplete peer/type compatibility remain explicit. Zero strict semantic attempts were launched; skipLibCheck/noCheck/noResolve is not used as a waiver.

Independent actual reply-transaction work is unqualified. A minimal fixture calls the real handler, native SQLite and mutation executor, mocking only downstream nudge. The first runner startup hit a denied ancestor lockfile read; cache was explicitly disabled. The second attempt exposed the unbuilt process-host default entry; the next config selected the checkout's actual source-export resolver. That materially changed run was stopped by the monitored output envelope and its positively owned descendants retired. It produced no passing transaction test. The guard failed to retain offending usage/largest counters, so neither the transient peak nor which dimension triggered can be reconstructed; final retained output below 64 MiB does not prove instantaneous compliance. No further runner or compiler was launched. Exact selected-session/bot attestation, wrong-same-bot-session, digest/readback, commit/read-mark, replay and rollback all remain unqualified by this packet.

Resources retain the 4,234,285,268-byte Home reserve, 1 GiB margin, original cumulative 64 MiB output budget, 8 MiB per-file bound and 1 MiB retained streams. No cleanup, alternate volume or policy relaxation occurred. Tooling read/network denial is not PMG OS/filesystem/IPC/credential transport confinement. Monitored aggregate limits are not kernel quotas.

Next prerequisites are the missing real Express type closure with exact peer/package compatibility and a resource-qualified actual RPC fixture/controller whose failing envelope counters are durable. No source acquisition, install or new attempt is authorized by this blocker receipt. Subsequent runtime work still needs native durable scheduler/delegation/first-delivery adapters, enforced private filesystem/IPC/egress/credential separation, exact artifact/runtime identity and tested replacement/rollback before any bounded source window or recurrence. No operational recipient/provider/mail/service/customer action, app build/install, schedule, grant or Home checkout use occurred in this stage.

Rollback is limited to these unused local review/scratch additions under an independently reviewed future instruction; do not remove frozen evidence, current PMG source or shared inputs automatically. Commands, configurations, process identities, capped streams, test preparation and exact source/controller deltas are pinned in this packet's manifest and the referenced scratch files.
''')
manifest = {}
for directory in [root, Path('.pmg-review/v4').resolve()]:
    for p in sorted(directory.rglob('*')):
        if p.is_file() and not p.is_symlink():
            manifest[str(p)] = {'sha256': sha(p), 'bytes': p.stat().st_size}
save('MANIFEST.json', {'files': manifest, 'excludesSelf': True, 'preservedReferences': retained})
print(json.dumps({'report': str(root), 'manifestSHA256': sha(root / 'MANIFEST.json'),
                  'resultSHA256': sha(root / 'RESULT.md'), 'retainedBytes': c.usage()[0],
                  'freeBytes': c.free(), 'sourceUnchanged': True,
                  'strictSemanticAttempts': 0, 'rpcQualified': False}))
