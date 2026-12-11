import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-correction-2026-12-04')
V1 = Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-2026-12-04')
SCRATCH = Path('.pmg-review').resolve()
BASE = '010d60b4e557381473bb7667f1f8d689e183b1ba'
LIMITS = json.loads((ROOT / 'remaining-stage-output-baseline.json').read_text())

def sha(data):
    return hashlib.sha256(data).hexdigest()

def free():
    stat = os.statvfs('.')
    return stat.f_bavail * stat.f_frsize

def usage():
    total = 0
    largest = 0
    for directory in (ROOT, SCRATCH):
        for path in directory.rglob('*'):
            if not path.is_file() or path.is_symlink():
                continue
            stat = path.stat()
            largest = max(largest, stat.st_size)
            old = LIMITS['existingFiles'].get(str(path))
            if old is None or old['size'] != stat.st_size or old['mtimeNs'] != stat.st_mtime_ns:
                total += stat.st_size
    return total, largest

def save(name, value):
    data = value if isinstance(value, bytes) else value.encode()
    used, largest = usage()
    assert free() > LIMITS['stopThresholdBytes'] + 1024 * 1024
    assert largest <= 8 * 1024 * 1024 and len(data) <= 8 * 1024 * 1024
    assert used + len(data) <= 64 * 1024 * 1024
    path = ROOT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(0o600)

def command(args):
    return subprocess.check_output(args, timeout=900)

assert free() >= 5_375_135_956
save('seal-correction.py', Path(__file__).read_bytes())
assert command(['git', 'rev-parse', 'HEAD']).decode().strip() == BASE
v1_pins = json.loads((ROOT / 'v1-pins-before.json').read_text())
v1_after = {str(path.relative_to(V1)): sha(path.read_bytes()) for path in V1.rglob('*') if path.is_file()}
assert v1_after == v1_pins
save('v1-preservation.json', json.dumps({'checkedFiles': len(v1_pins), 'mismatches': [], 'addedFiles': [], 'removedFiles': []}, indent=2))

old_manifest = json.loads((V1 / 'source-manifest.json').read_text())
old_paths = {row['path'] for row in old_manifest['files']}
new_test = 'src/main/persistence/scheduling-automations/automation-native-action-persistence.test.ts'
paths = sorted(old_paths | {new_test})
manifest = []
full_patch = command(['git', 'diff', '--binary'])
delta = bytearray()
for path in paths:
    after = Path(path).read_bytes()
    before = (V1 / 'source-after' / path).read_bytes() if path in old_paths else None
    base = subprocess.run(['git', 'show', f'{BASE}:{path}'], capture_output=True, timeout=900)
    row = {'path': path, 'baseSHA256': sha(base.stdout) if base.returncode == 0 else None,
           'v1SHA256': sha(before) if before is not None else None, 'afterSHA256': sha(after)}
    manifest.append(row)
    if before is not None:
        save('source-before-v1/' + path, before)
    if base.returncode == 0:
        save('source-before-base/' + path, base.stdout)
    else:
        patch = subprocess.run(['git', 'diff', '--no-index', '--binary', '--', '/dev/null', path], capture_output=True, timeout=900)
        assert patch.returncode == 1
        full_patch += patch.stdout
    save('source-after/' + path, after)
    if before != after:
        original = V1 / 'source-after' / path if before is not None else Path('/dev/null')
        patch = subprocess.run(['git', 'diff', '--no-index', '--binary', '--', str(original), path], capture_output=True, timeout=900)
        assert patch.returncode == 1
        for line in patch.stdout.splitlines(keepends=True):
            if line.startswith(b'diff --git '):
                line = f'diff --git a/{path} b/{path}\n'.encode()
            elif line.startswith(b'--- ') and before is not None:
                line = f'--- a/{path}\n'.encode()
            elif line.startswith(b'+++ '):
                line = f'+++ b/{path}\n'.encode()
            delta.extend(line)
save('source-from-base.patch', full_patch)
save('correction-from-v1.patch', bytes(delta))
save('source-manifest.json', json.dumps({
    'base': BASE, 'v1PatchSHA256': old_manifest['patchSHA256'],
    'fullPatchSHA256': sha(full_patch), 'correctionPatchSHA256': sha(bytes(delta)), 'files': manifest
}, indent=2))
subprocess.run(['git', 'diff', '--check'], check=True, timeout=900)
subprocess.run(['git', 'apply', '--reverse', '--check', str(ROOT / 'source-from-base.patch')], check=True, timeout=900)
subprocess.run(['git', 'apply', '--reverse', '--check', str(ROOT / 'correction-from-v1.patch')], check=True, timeout=900)
save('git-status-final.txt', command(['git', 'status', '--short']))

pins = json.loads((ROOT / 'cache-pins-before.json').read_text())
changed = [path for path, digest in pins['files'].items() if sha(Path(path).read_bytes()) != digest]
added = []
for directory in pins['packages']:
    package = Path(directory)
    for path in package.rglob('*'):
        if path.is_file() and 'node_modules' not in path.relative_to(package).parts and str(path) not in pins['files']:
            added.append(str(path))
assert not changed and not added
save('cache-preservation.json', json.dumps({'packages': len(pins['packages']), 'files': len(pins['files']), 'changed': changed, 'added': added}, indent=2))
save('tests-final.txt', (ROOT / 'tests-iteration-3.txt').read_bytes())
save('test-config.mjs', Path('.pmg-review/v2/vitest.config.mjs').read_bytes())
save('tooling-output-guard-original-hold.json', json.dumps({
    'freeBytes': 5_726_031_872, 'originalRequiredBytes': 5_844_898_004,
    'shortfallBytes': 118_866_132, 'compilerStarted': False,
    'coordinatorEscalation': 'msg_6732200ee4f6',
    'revisedLaunchThresholdBytes': 5_375_135_956, 'homeReserveUnchangedBytes': 4_234_285_268
}, indent=2))
save('semantic-confined-supervisor-failure.txt', '''The one authorized confined semantic attempt was launched with the pinned config, direct cached compiler, isolated HOME/TMP and the already probed read-denial profile.
The supervisor failed before result persistence:
Traceback (most recent call last):
  File ".pmg-review/v2/supervise-semantic.py", line 204, in <module>
    reap_group()
  File ".pmg-review/v2/supervise-semantic.py", line 152, in reap_group
    os.killpg(process.pid, signal.SIGTERM)
PermissionError: [Errno 1] Operation not permitted
The compiler's exit status and in-memory bounded stream were not retained; no semantic pass, selected-source pass or successful owned-group reaping is certified.
No compiler retry or supervisor rerun followed this failure.
''')

ps = command(['ps', '-axo', 'pid,ppid,pgid,stat,command']).decode().splitlines()
live = []
for line in ps[1:]:
    fields = line.split(None, 4)
    if len(fields) != 5:
        continue
    executable = fields[4].split(None, 1)[0]
    if Path(executable).name == 'tsgo' or (
        Path(executable).name in ('node', 'sandbox-exec') and 'tsconfig.semantic-final.json' in fields[4]
    ) or (Path(executable).name.startswith('python') and 'supervise-semantic.py' in fields[4]):
        live.append(line)
save('compiler-process-readback.json', json.dumps({
    'command': ['ps', '-axo', 'pid,ppid,pgid,stat,command'],
    'matchingCompilerOrSupervisorProcesses': live,
    'limit': 'No matching process is visible; the failed supervisor did not retain PID/exit or prove group retirement.'
}, indent=2))

selected = set(paths)
diagnostics = []
for line in (ROOT / 'semantic-iteration-2.txt').read_text().splitlines():
    if any(line.startswith(path + '(') for path in selected):
        diagnostics.append(line)
save('semantic-evidence-status.json', json.dumps({
    'unconfinedIterations': {
        '1': 'Failed semantic diagnostic attempt; retained actual delta type errors and config library errors, but ancestor module lookup makes this unqualified evidence.',
        '2': 'Failed semantic diagnostic attempt after type fixes; actual ancestor node_modules/native declarations were read, so this is diagnostic-only and not an approved semantic result.',
        '2SelectedDiagnosticLines': diagnostics,
        'observedMissingModule': 'fflate',
        'observedUnchangedBaseline': 'TS2451 candidateBuildHash redeclarations at orcad-installed-activation.ts:97 and :160',
        'readSetLimit': 'The complete read set of those runs was not recorded; retained diagnostics show ancestor root inputs. They are not treated as pinned-closure validation.'
    },
    'confinedAttempts': 1,
    'confinedResult': 'Blocked: supervisor cleanup signalling returned EPERM before exit/status/stream sealing.',
    'semanticCleanClaim': False,
    'rpcReplyTransactionTest': 'Not run; helper tests are not an RPC transaction test. Exact handler wiring and full runtime semantic validation remain unqualified.',
    'nextPrerequisite': 'A separately authorized checker run needs a verified retirement/capture supervisor and a complete pinned type closure; no retry/build/install is authorized or performed here.'
}, indent=2))

save('RESULT.md', f'''# PMG correction: source fixed, semantic validation blocked

The native updates.action authoring bypass is closed. All 69 focused synthetic tests pass: the original 53 cases remain, plus 16 actual persistence-boundary cases. PMG remains unavailable/inactive before source transport. No clean semantic, native RPC transaction or runtime-readiness claim is made.

## Exact corrected source

Base remains `{BASE}` in the same independent checkout. Full source patch SHA256 is `{sha(full_patch)}`; correction from frozen v1 SHA256 is `{sha(bytes(delta))}`. `source-manifest.json` pins base, v1 and final SHA256 for all 12 files, with source-before-base, source-before-v1 and source-after snapshots. The v1 packet's 39 files, its original 53-case evidence and parent review pins remain unchanged. No Home/intake checkout or evidence was modified.

`mergeAutomationUpdate` now refuses an own action property in updates before state projection, merge or effects, in addition to its existing current.action guard. Null, undefined, malformed and exact-looking action payloads all refuse. Omitted-action ordinary create/merge/update behavior remains covered and unchanged.

Semantic diagnostics also exposed real v1 type defects. Receipt and message readback seams now use OmitThisParameter of the exact native method types and bind actual OrchestrationDb methods to their owner through pmgReceiptStore/pmgMessageReadback. Parameters and return types come directly from native runtime types; no type stubs erase the reviewed boundaries. The selected destination is now an exact literal type. One negative test's intentional invalid release UID uses an explicit mutation cast. Existing 53 cases were retained, with their boundary injection adjusted to the bound adapter.

## Tests and exact limits

The new suite imports and calls real createAutomation, mergeAutomationUpdate and updateAutomation, using in-memory persisted state and counted flush/creation callbacks. Unsupported create, ordinary-row conversion through updates.action and edits to an action row prove zero mutation/flush and refusal before state access/projection. The ordinary omitted-action path performs real creation, pure merge and stored update. Only the unrelated managed-SSH migration-fence module is mocked in this suite; local ownership/projection/schedule/definition logic is real. This does not qualify SSH migration behavior or a running application database.

`tests-iteration-1.txt` retains six failed test assertions caused by assuming returned launch-setup projections were the stored row. Corrected assertions compare the real stored row identity and persistence state. `tests-iteration-2.txt` and `tests-iteration-3.txt` both retain all 69 passing cases. `tests-final.txt` is the final passing run, after the native type-binding corrections. The original v1 failed/53-case evidence is not rewritten.

Exact native reply RPC transaction wiring remains untested. The existing helper snapshot/readback tests do not stand in for invoking ORCHESTRATION_REPLY_METHOD or its atomic transaction. No broad fixture/native app/service test was introduced to simulate that missing qualification.

## Semantic blocker and tooling incident

The first actual strict semantic run used real runtime types and found native this-context, destination-literal and negative-test literal errors that syntax-only validation had missed; these source defects were corrected. The ES2023 library choice was corrected to ESNext for existing Promise.withResolvers/Map.groupBy code. Both early diagnostic runs also resolved ancestor checkout node_modules/native declarations through ordinary module lookup. They are retained as diagnostic-only, not approved pinned-input or semantic-clean evidence. The second log had no diagnostic lines in the selected delta, but that does not establish a valid selected-source pass. Retained baseline/missing-input diagnostics include duplicate candidateBuildHash declarations (TS2451 at lines 97/160) and missing fflate; the complete early read set was not captured.

The original capacity guard correctly stopped a prospective confined run before launch at 5726031872 free bytes versus its 5844898004 requirement; that failed guard is preserved. Root then authorized only one remaining noEmit semantic attempt plus sealing, with a 64 MiB new-output allowance, unchanged 4234285268 Home reserve, 1 GiB margin and exact 5375135956 launch threshold. A fresh check passed. Config explicitly disables emit, incremental, declaration/maps/build-info and plugins, and uses isolated owned HOME/TMP and a direct pinned cached compiler. No stubs, package manager, install, sync or build is used.

The already-probed tooling read-denial profile permits this checkout/public cache and denies other /Users source data; its source-free denied-read probe returned EPERM as expected. It is tooling isolation only, not PMG execution confinement. The supervisor sets an 8 MiB child RLIMIT_FSIZE ceiling, keeps at most 960 KiB of combined raw/selected stream evidence in memory, monitors aggregate new outputs/free space and imposes a 900-second deadline. Aggregate monitoring is not a kernel quota. The supervisor then failed with EPERM at process-group signalling before result persistence. The compiler exit and in-memory stream were lost; successful owned-group retirement cannot be certified. The observed process readback has no matching compiler/supervisor process, with that evidence limit stated explicitly. No compiler or supervisor retry followed. `semantic-confined-supervisor-failure.txt`, the exact supervisor, pinned execution inputs and status JSON preserve this blocker rather than claiming a semantic pass.

## Preservation, bounds and readiness

All 105 pinned public-cache packages/8261 files remain byte-identical, with no added files inside their roots. New symlinks/configs are only in this checkout. Existing early ancestor resolution is disclosed above; there was no intentional protected Home checkout read/use and no Home/source/build mutation. No source acquisition, provider/model/native delivery, customer/business write, application/profile/runtime-DB mutation, grant, schedule, build, install, deployment, commit, PR or push occurred; the coordinator reporting channel is separately authorized.

Final source/report sealing enforces the authorized 64 MiB new-output and 8 MiB per-file checks before every write and preserves the Home reserve plus margin. `resource-final.json` records final usage and free space. Output/free-space supervision remains a userspace observation rather than a kernel aggregate guarantee. There was no cleanup/deletion or alternate workspace/builder.

Independent source review can assess the corrected guard, true persistence-boundary tests and explicit native method bindings. Semantic qualification is still blocked by the failed confined supervisor and incomplete qualified type-closure evidence; native reply transaction wiring remains unqualified. Existing enforced OS/filesystem/IPC/egress/credential isolation, reviewed manifest, runtime-owned unattended delegation and durable scheduler first-delivery adapter remain prerequisites before any transport. No activation or fresh mutation fallback is enabled. Rollback is to leave this unused, uncommitted source and its private packet unused.
''')

save('resource-final.json', json.dumps({
    'freeBytes': free(), 'homeReserveBytes': 4_234_285_268, 'marginBytes': 1_073_741_824,
    'launchThresholdBytes': 5_375_135_956, 'stopThresholdBytes': 5_308_027_092,
    'newOutputBytesAtSealing': usage()[0], 'largestOutputFileBytes': usage()[1],
    'newOutputCapBytes': 67_108_864, 'perFileCapBytes': 8_388_608,
    'compilerAttemptsAfterRevisedAuthorization': 1, 'compilerRetries': 0,
    'syntheticCompilerHomeFiles': [str(path.relative_to(SCRATCH)) for path in (SCRATCH / 'v2/semantic-home').rglob('*') if path.is_file()],
    'syntheticCompilerTempFiles': [str(path.relative_to(SCRATCH)) for path in (SCRATCH / 'v2/semantic-tmp').rglob('*') if path.is_file()],
    'limitation': 'Monitoring and pre-write checks are not a kernel aggregate quota; the supervisor failed at group signalling and did not persist a final monitor trace.'
}, indent=2))
inventory = {str(path.relative_to(ROOT)): sha(path.read_bytes()) for path in ROOT.rglob('*') if path.is_file() and path.name != 'evidence-hashes.json'}
save('evidence-hashes.json', json.dumps({'algorithm': 'SHA256', 'selfExcluded': 'evidence-hashes.json', 'files': inventory}, indent=2))
print(json.dumps({'packet': str(ROOT), 'fullPatchSHA256': sha(full_patch), 'correctionPatchSHA256': sha(bytes(delta)),
                  'files': len(paths), 'v1PreservedFiles': len(v1_pins), 'cachePreservedFiles': len(pins['files']),
                  'newOutputBytes': usage()[0], 'freeBytes': free(), 'semanticStatus': 'blocked'}, indent=2))
