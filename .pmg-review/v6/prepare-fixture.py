import gzip
import importlib.util
import json
import os
from pathlib import Path
import resource

spec = importlib.util.spec_from_file_location('controller', '.pmg-review/v6/controller.py')
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
entry = json.loads((c.ROOT / 'entry.json').read_text())
phase_base = entry['retainedBytes']
assert c.sha('/usr/local/bin/node') == '91d3afb67a7dc211f642f2328f822505ff1c1ad381e98ffdd21b003970deeeda'
assert c.free() >= c.LAUNCH_FREE
c.budget(2 * 1024 * 1024)
assert c.usage()[0] - phase_base < 2 * 1024 * 1024
inputs_path = c.SCRATCH / 'bundle-inputs-final.json.gz'
inputs = json.loads(gzip.decompress(inputs_path.read_bytes()))
assert not inputs['missingBranches']
assert all(c.sha(p) == digest for p, digest in inputs['pins'].items())
binary = Path(inputs['esbuildBinary'])
state = c.SCRATCH / 'boundary-state'
state.mkdir(mode=0o700)
foreign = state / 'foreign-write.bin'
c.save_new(foreign, b'source-free-foreign-fixture')
foreign_hash = c.sha(foreign)
bundles = c.SCRATCH / 'bundles'
bundles.mkdir(mode=0o700)

def policy(name, writes):
    text = (c.SCRATCH / 'tooling.sb').read_text()
    text += '(deny file-write* (require-all ' + ' '.join('(require-not (literal ' + json.dumps(str(p)) + '))' for p in writes) + '))\n'
    executables = [Path('/usr/local/bin/node').resolve(), binary.resolve()]
    text += '(deny process-exec (require-all ' + ' '.join('(require-not (literal ' + json.dumps(str(p)) + '))' for p in executables) + '))\n'
    path = c.SCRATCH / name
    c.save_new(path, text.encode())
    return path

def limits():
    resource.setrlimit(resource.RLIMIT_FSIZE, (2 * 1024 * 1024, 2 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

c.child_limits = limits
c.STREAM_CAP = 256 * 1024
c.PROFILE = policy('boundary-control.sb', [state / 'owned-write.bin'])
c.CHILD = c.SCRATCH / 'check-write-boundary.cjs'
preflight = {'phaseBaseBytes': phase_base, 'retainedBeforeLaunch': c.usage()[0],
    'freeBytes': c.free(), 'preparationCeilingBytes': 8 * 1024 * 1024,
    'kernelWriteBound': {'controlOneLiteralFileMaxBytes': 2 * 1024 * 1024,
                         'preparationTwoLiteralFilesMaxBytes': 4 * 1024 * 1024,
                         'parentMetadataCaptureEvidenceReservedMaxBytes': 2 * 1024 * 1024},
    'noArtifactWriteBeforeMemoryBoundsAndPrepinChecks': True,
    'samePublicInputHashesVerified': len(inputs['pins']),
    'boundaryProfileSHA256': c.sha(c.PROFILE), 'childSHA256': c.sha(c.CHILD),
    'nativeBinarySHA256': c.sha(binary), 'inputManifestSHA256': c.sha(inputs_path),
    'limitations': 'Finite literal file-write policy plus inherited RLIMIT_FSIZE bounds child file lengths; telemetry is sampled and not a kernel aggregate quota. Preparation contains only this control and exactly two artifacts.'}
c.save_new(c.ROOT / 'preparation-resource-preflight.json', preflight)
row = c.run_case('finite-write-boundary', mode='normal', max_seconds=8)
assert row['exitAuthoritative'] and row['rootExit'] == 0 and row['residual'] == {} and not row['errors'], row
case = c.ROOT / 'control-finite-write-boundary'
observation = json.loads((case / 'combined-stream.txt').read_text())
assert observation['positiveOwnedWrite'] and observation['ownedAnonymousIpc'] and observation['ownedWorkerThread']
assert observation['foreignOverwrite'] in ['EPERM', 'EACCES'] and observation['unlistedCreate'] in ['EPERM', 'EACCES']
assert observation['foreignExecutable'] in ['EPERM', 'EACCES'] and observation['unlistedUnixIpcDenied']
assert c.sha(foreign) == foreign_hash and not (state / 'unlisted-create.bin').exists()
c.save_new(c.ROOT / 'write-boundary-verdict.json', {'passed': True, 'observation': observation,
    'receiptSHA256': c.sha(case / 'receipt.json'), 'foreignBeforeAfterSHA256': foreign_hash,
    'profileSHA256': c.sha(c.PROFILE), 'scope': 'Source-free tooling boundary, not PMG runtime confinement.'})
assert c.usage()[0] - phase_base < 2 * 1024 * 1024
assert c.free() >= c.LAUNCH_FREE
c.budget()
c.PROFILE = policy('bundle-preparation.sb', [bundles / name for name in ['journal-sql-worker-entry.js', 'journal-sql-reader-entry.js']])
c.CHILD = c.SCRATCH / 'prepare-workers.cjs'
c.save_new(c.ROOT / 'preparation-command-pins.json', {'profileSHA256': c.sha(c.PROFILE),
    'childSHA256': c.sha(c.CHILD), 'sourceInputManifestSHA256': c.sha(inputs_path),
    'sameFixtureBuildOptions': {'bundle': True, 'platform': 'node', 'format': 'cjs', 'logLevel': 'silent'},
    'reviewAdditions': {'write': False, 'metafile': True, 'hashCheckingOnLoad': True},
    'outputLimitBytesEach': 2 * 1024 * 1024, 'streamLimitBytes': c.STREAM_CAP})
row = c.run_case('prepare-two-journal-workers', mode='normal', max_seconds=120)
case = c.ROOT / 'control-prepare-two-journal-workers'
result = json.loads((case / 'combined-stream.txt').read_text())
c.save_new(c.ROOT / 'preparation-result.json', {'controller': row, 'builder': result})
if row['rootExit'] != 0 or not row['exitAuthoritative'] or row['residual'] or row['errors']:
    raise SystemExit('HOLD: exact preparation failure retained; no worker/store/RPC execution')
assert result['preparation'] == 'checked-in-memory'
for output in result['outputs']:
    assert output['bytes'] <= 2 * 1024 * 1024
    assert c.sha(output['path']) == output['sha256']
assert c.usage()[0] - phase_base <= 8 * 1024 * 1024
c.save_new(c.ROOT / 'fixture-artifacts-verdict.json', {'qualifiedPreparation': True,
    'outputs': result['outputs'], 'actualLoadedInputs': len(result['loadedInputs']),
    'sourceSubsetCheckedBeforeArtifacts': True, 'freshArtifactHashesRechecked': True,
    'newPreparationBytes': c.usage()[0] - phase_base,
    'binding': 'JournalSqlDatabase.open({writerPath, readerPath}) / actual record-store location overrides; no production worker-resolution change.',
    'executionQualified': False, 'nativeRpcQualified': False})
print(json.dumps({'preparation': 'qualified', 'outputs': result['outputs'], 'newBytes': c.usage()[0] - phase_base}))
