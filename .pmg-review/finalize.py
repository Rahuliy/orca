import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-2026-12-04')
BASE = '010d60b4e557381473bb7667f1f8d689e183b1ba'

def run(args):
    return subprocess.check_output(args)

def save(name, value):
    path = ROOT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value if isinstance(value, bytes) else value.encode())
    path.chmod(0o600)

def sha(value):
    return hashlib.sha256(value).hexdigest()

assert run(['git', 'rev-parse', 'HEAD']).decode().strip() == BASE
free = os.statvfs('.').f_bavail * os.statvfs('.').f_frsize
remaining = 4_234_285_268 + 536_870_912 + 1_073_741_824
assert free >= remaining, (free, remaining)
paths = run(['git', 'diff', '--name-only']).decode().splitlines()
paths += [
    'src/shared/automations/pmg-fixed-action.ts',
    'src/main/automations/pmg-native-delivery.ts',
    'src/main/automations/pmg-owner-reply.ts',
    'src/main/automations/pmg-native-action.test.ts',
]
paths = sorted(set(paths))
manifest = []
patch = run(['git', 'diff', '--binary'])
for path in paths:
    after = Path(path).read_bytes()
    before = subprocess.run(['git', 'show', f'{BASE}:{path}'], capture_output=True)
    row = {'path': path, 'beforeSHA256': None, 'afterSHA256': sha(after)}
    if before.returncode == 0:
        row['beforeSHA256'] = sha(before.stdout)
        save('source-before/' + path, before.stdout)
    else:
        new_patch = subprocess.run(['git', 'diff', '--no-index', '--binary', '--', '/dev/null', path], capture_output=True)
        assert new_patch.returncode == 1
        patch += new_patch.stdout
    save('source-after/' + path, after)
    manifest.append(row)
save('source.patch', patch)
save('source-manifest.json', json.dumps({
    'base': BASE,
    'baseTree': run(['git', 'rev-parse', 'HEAD^{tree}']).decode().strip(),
    'patchSHA256': sha(patch),
    'files': manifest,
}, indent=2))
save('base-tree.txt', run(['git', 'ls-tree', '-r', BASE]))
save('git-status.txt', run(['git', 'status', '--short']))
subprocess.run(['git', 'diff', '--check'], check=True)
subprocess.run(['git', 'apply', '--reverse', '--check', str(ROOT / 'source.patch')], check=True)

pins = json.loads((ROOT / 'dependency-pins-before.json').read_text())
changed = [path for path, digest in pins['files'].items() if sha(Path(path).read_bytes()) != digest]
added = []
for package in pins['packages']:
    package = Path(package)
    for file in package.rglob('*'):
        if file.is_file() and 'node_modules' not in file.relative_to(package).parts and str(file) not in pins['files']:
            added.append(str(file))
assert not changed and not added, (changed, added)
save('dependency-preservation.json', json.dumps({
    'checkedFiles': len(pins['files']), 'checkedPackages': len(pins['packages']),
    'changedFiles': changed, 'addedFiles': added, 'storeWritesByWorker': 0,
}, indent=2))

config = Path('.pmg-review/vitest.config.mjs').read_bytes()
save('test-config.mjs', config)
save('test-aliases.json', Path('.pmg-review/paths.json').read_bytes())
tracked = [row['path'] for row in manifest]
compiler = json.loads(Path('.pmg-review/paths.json').read_text())['typescript'] + '/bin/tsc'
command = ['/usr/local/bin/node', compiler, '--ignoreConfig', '--noCheck', '--noEmit', '--noResolve', '--target', 'esnext', '--module', 'esnext', *tracked]
syntax = subprocess.run(command, capture_output=True, text=True, timeout=900)
assert syntax.returncode == 0, syntax.stdout + syntax.stderr
save('syntax-check.json', json.dumps({
    'command': command, 'exit': syntax.returncode, 'stdout': syntax.stdout, 'stderr': syntax.stderr,
    'limit': 'Syntax only: noCheck/noResolve is not semantic type checking.',
}, indent=2))
metadata = run(['/Applications/Orca.app/Contents/Resources/bin/orca', 'worktree', 'show', '--worktree', 'path:' + str(Path.cwd()), '--json'])
save('workspace-readback.json', metadata)
worktree = json.loads(metadata)['result']['worktree']
assert worktree['parentWorktreeId'] is None and worktree['head'] == BASE and worktree['baseRef'] == BASE

save('capacity.json', json.dumps({
    'freeBytesAtStart': 7_902_576_640,
    'freeBytesFinal': free,
    'homeReserveBytes': 4_234_285_268,
    'remainingBoundedScratchAndMarginBytes': 536_870_912 + 1_073_741_824,
    'remainingRequirementBytes': remaining,
    'requirementMet': free >= remaining,
    'allocatedDuKiB': {
        'checkout': int(run(['du', '-sk', '.']).decode().split()[0]),
        'testScratch': int(run(['du', '-sk', '.pmg-review']).decode().split()[0]),
        'packet': int(run(['du', '-sk', str(ROOT)]).decode().split()[0]),
    },
    'limits': {'sourcePlusReviewTestBytes': 1_610_612_736, 'testOutputBytes': 536_870_912},
}, indent=2))
save('effect-counts.json', json.dumps({
    'realSourceCapture': 0, 'providerOrModelTurns': 0, 'deliverySendOrReply': 0,
    'businessWrites': 0, 'appProfileOrRuntimeDatabaseWrites': 0,
    'grantsOrSchedules': 0, 'builds': 0, 'installsOrSyncsOrDownloads': 0,
    'commitsPrPushDeploy': 0,
    'syntheticEffectsPerCase': '0 or 1, asserted by 53 focused cases',
    'syntheticReplyRowsPerCase': 'at most one; repeated reads return the same row, not a new acknowledgement',
    'nativeMetadataReads': 'Installed Orca skills/help/worktree-show/worker-show only; coordinator worker_done is separately authorized.',
}, indent=2))

save('RESULT.md', '''# PMG native fixed action: inactive source delta

53 isolated synthetic tests pass. PMG remains inactive on every host: there is no supported enforcement or unattended delivery adapter, no eligible saved configuration, and no advertised PMG capability. Source only; no commit, PR, push, build, install or deployment.

## Source identity and placement

Base and current HEAD are exactly `010d60b4e557381473bb7667f1f8d689e183b1ba`. `workspace-readback.json` proves local repo `1e090d7f-360e-4229-8d93-4fbc36654ccd`, the independently selected workspace, exact baseRef, and null parent/lineage. The worker ran no setup, package manager or dependency sync; the initial checkout had no node_modules. The readback does not expose the creator's setup decision, so “setup skipped at creation” remains the commissioning assertion, not independent runtime evidence; root should retain the original create receipt.

`source-manifest.json` pins exact base/after SHA256 for every changed/new file and the combined `source.patch` identity. `base-tree.txt` pins every base Git blob. Reverse patch validation and `git diff --check` passed. `source-before/` and `source-after/` contain only this delta's source, never Home source. No files from the prohibited checkout were read or used. Only the required CONTRACTS/RESULT/proposal and public root reports outside it were read. The prior offline 22-case packet and Home evidence were not edited or unsealed.

## What exists in this source

The exact internal `pmg-intake-disposition/v1` registration is unavailable and its reviewed manifest is null. Strict binding schema fixes principal/customer/UID and Gordon bot/session/item97; item107 is not a target. There is no executable/argv/command field, precheck acquisition, model call or business writer. `no_change` is a genuine permitted disposition.

Both scheduler target resolution and the shared manual/scheduled launch runner refuse any present action before precheck, agent handoff or fallback. Public create/update schemas reject the reserved action field instead of silently dropping it; native persistence creation refuses action input and updates cannot convert an action row to an agent. No native action record is authored. Downgrade safety currently comes from refusing authoring and having no eligible saved record, not a claim that an older binary understands this new field. Omitted-action legacy behavior is unchanged.

The internal uninstalled delivery seam resolves authority from a trusted runtime callback, never input/session/env text. It requires a durable first-delivery claim, then checkpoints original UUID, original runtime caller fingerprint, exact method/hash and source-free params using the existing native mutation receipt store before a possible send. The native executor, not this adapter, owns the actual send receipt. Repeated wake/restart/recovery can only inspect the original receipt under exact caller/method/payload with requireExisting; no recovery branch calls send. Missing/absent/pruned/pending/mismatched/failed receipts or lost UUID HOLD. Intent receipts stay pending deliberately so native completed-receipt pruning cannot silently erase the run's identity; existing ledger capacity refuses instead. Recovery has no new mutation fallback.

Receipt acceptance is explicitly `ownerAcknowledged:false`. The read-only owner projection first verifies the original journal and caller-bound completed send receipt, then the exact stored original and `reply_to`, exact selected sender session and bot attestation, recipient, run/artifact/binding digests and release item UID. The existing plain-reply transaction now captures a narrowly scoped PMG owner attestation from the already-resolved native session caller and native bot membership. Another chat of the same bot, missing authentication, body/thread text or an unverified negative reply never establishes acknowledgement. Existing public message projections continue to strip raw `answer_sender_snapshot` and `reply_to`. No new public mail API is introduced. Exact late readback can resolve the same immutable original run; it performs no new send or write. Verified rejection is separate from acknowledgement.

These are new internal source contracts, not existing public APIs or installed support. The production scheduler never reaches the delivery seam. `resolveSender`, `hashSend`, `ownsRun`, `claimFirstDelivery` and `send` are explicit uninstalled native adapter obligations, not implemented credential delegation or OS policy. Synthetic callbacks are not native authority. In particular, the synthetic durable first-delivery table is test-only evidence, not a new runtime schema or a claim that a native scheduler checkpoint adapter is installed.

## Validation and bounds

`tests-final-command.json` and `tests-final.txt` record the direct pinned Node/Vitest command: 53 cases, one file, all pass. Existing receipt-store methods and real SQLite transactions are exercised in isolated in-memory databases; downstream effects and runtime delegation/run ownership are synthetic. The shared launch runner, public authoring schemas, delivery receipt/recovery interfaces, owner snapshot capture and readback are real source. Only unrelated agent launch-step timing imports are mocked to keep this selected closure isolated. This does not test whole-app composition, native authority or installed receipt acceptance.

Cases cover wrong initial authority/caller/action/run, wrong same-bot session first, binding/manifest/UID/context drift, scheduled/manual/event/downgraded refusal, no agent/precheck fallback, stale and in-progress/concurrent fences, durable intent before effect, pre-UUID and lease/caller-loss crash boundaries, lost acknowledgement, repeated restart/wake, absent/pruned/pending/completed/mismatched/failed receipts, lost UUID/intent, wrong reply link/session/digests/release, unverified negative evidence, verified rejection and exact late readback. Each case asserts at most one fake send; owner readback does not synthesize another reply row.

The payload has only fixed identity, UUIDs, SHA256 and disposition, with no source body or provider handle. Intent body is capped at 2048 characters, accepted receipt at 16384, owner reply at 2048, private snapshot parse at 4096, and exposed IDs at 256. Errors are fixed HOLD reasons; raw exception strings and snapshots are never returned. Native rows and receipts in tests are synthetic, never recipient acceptance.

`syntax-check.json` is syntax-only TypeScript with noCheck/noResolve, not semantic type checking. The task prohibited package commands, so `pnpm check:changed` was not run. `timeout` is unavailable; the foreground harness enforced the same 900-second deadline via Python subprocess timeout. No test/app process was launched visibly; ORCA_BACKGROUND_LAUNCH=1 was set.

The unchanged base has duplicate block-scoped `candidateBuildHash` declarations at lines 97 and 160 of `orcad-installed-activation.ts`; the one-file static TypeScript diagnostic is retained in `baseline-parser-defect-typescript.json`. No unrelated fix was imported. Node's separate --check returned zero and is retained as such, not presented as proof of a clean baseline. No broad baseline test or app/package build was attempted.

All 105 resolved public-cache packages and 8261 files were hashed before test execution; required dependency closure was present. Cache aliases/symlinks are only in this new workspace, with Vite cache under .pmg-review. `dependency-preservation.json` verifies all pinned bytes unchanged and no files added inside those package roots. Node SHA256 matches preflight; no shared store mutation, Home node_modules, new toolchain, download or install was used. `capacity.json` records same-volume reserve checks and allocation; source/review/test allocation is below 1.5 GiB and scratch below 512 MiB. The reserved 4234285268 Home bytes plus remaining bounded needs and margin remain available.

## Exact release prerequisites

1. A supported enforced PMG policy must deny unapproved filesystem, runtime DB/IPC, credential and egress access before trusted source acquisition; isolate credential-bearing approved Apps/account/catalog capture from deterministic disposition; enforce private roots/quotas, literal process launch, UID, deadline/output caps, cancellation/lease withdrawal and descendant retirement. The runtime needs a positive verified enforcement receipt bound to the reviewed exact manifest/artifact. There is no such policy in this base; argv/env/hashes do not supply one.
2. Implement/review a runtime-owned unattended delegation for this exact action and run, separate from a caller session ID, environment, transport installation fingerprint or background-wake name. Base background-wake authority is limited to its session's own destinations and cannot be reused as Gordon delegation. Wire the durable first-delivery claim to authoritative scheduler run storage and native cancellation/lease checks. It cannot be an in-memory flag.
3. Bind send to the existing native mutation executor's exact authenticated caller and `replayStableCallerParams` hash with the persisted original UUID; qualify real acceptance and private owner reply capture/readback in a separately reviewed artifact. The base's contract2 fence permits worker_done/agent.send, not ordinary status-send recovery; this delta never invokes a status-send retry and uses read-only/requireExisting inspection only. Any future native replay route must preserve that enforced no-fresh-mutation boundary.
4. Approve/pin the exact executable, source/config hashes, private capture/disposition manifest and source-free delivery binding. Only then review authoring/serialization/negotiation, downgraded-host refusal, operational qualification and item97 activation independently. No activation/schedule/grant or first firing is selected here. Installed metadata is not changed or qualified by this checkout.

Rollback is to leave this unused uncommitted source and private packet unused. There is no runtime/config/profile/DB migration, grant, schedule or delivered message to undo. Root owns the reply to msg_0ba537eb323f under item97.
''')

print(json.dumps({'packet': str(ROOT), 'patchSHA256': sha(patch), 'files': len(paths), 'cacheFilesUnchanged': len(pins['files']), 'freeBytes': free}, indent=2))
