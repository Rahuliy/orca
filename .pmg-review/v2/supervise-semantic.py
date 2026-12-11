import collections
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import selectors
import signal
import subprocess
import time

ROOT = Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-correction-2026-12-04')
SCRATCH = Path('.pmg-review').resolve()
CWD = Path.cwd()
CACHE = Path('/Users/rahuliyer/Library/pnpm/store/v11/links')
BASELINE = json.loads((ROOT / 'remaining-stage-output-baseline.json').read_text())
CONFIG = Path('.pmg-review/v2/tsconfig.semantic-final.json')
POLICY = Path('.pmg-review/v2/pinned-inputs.sb')
DEADLINE_SECONDS = 900
NEW_OUTPUT_CAP = 64 * 1024 * 1024
FILE_CAP = 8 * 1024 * 1024
HEAD_CAP = 64 * 1024
TAIL_CAP = 832 * 1024
SELECTED_DIAGNOSTIC_CAP = 64 * 1024

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def output_usage():
    total = 0
    largest = 0
    for directory in (ROOT, SCRATCH):
        for path in directory.rglob('*'):
            if not path.is_file() or path.is_symlink():
                continue
            stat = path.stat()
            largest = max(largest, stat.st_size)
            before = BASELINE['existingFiles'].get(str(path))
            if before is None or before['size'] != stat.st_size or before['mtimeNs'] != stat.st_mtime_ns:
                total += stat.st_size
    return total, largest

def free_bytes():
    stat = os.statvfs(CWD)
    return stat.f_bavail * stat.f_frsize

def save(name, data):
    payload = data if isinstance(data, bytes) else json.dumps(data, indent=2).encode()
    assert len(payload) <= FILE_CAP, (name, len(payload))
    used, largest = output_usage()
    assert largest <= FILE_CAP and used + len(payload) <= NEW_OUTPUT_CAP
    path = ROOT / name
    path.write_bytes(payload)
    path.chmod(0o600)

config = json.loads(CONFIG.read_text())
assert config['compilerOptions']['noEmit'] is True
assert config['compilerOptions']['incremental'] is False
assert config['compilerOptions'].get('noCheck', False) is False
assert config['compilerOptions'].get('noResolve', False) is False
assert not config['compilerOptions'].get('plugins')
assert not (ROOT / 'semantic-confined-supervisor-result.json').exists(), 'Single attempt already recorded'
pins = json.loads((ROOT / 'cache-pins-before.json').read_text())
for path, digest in pins['files'].items():
    assert sha(Path(path)) == digest, path

paths = json.loads(Path('.pmg-review/paths.json').read_text())
compiler = Path(paths['typescript']) / 'bin/tsc'
node = Path('/usr/local/bin/node')
assert sha(node) == '91d3afb67a7dc211f642f2328f822505ff1c1ad381e98ffdd21b003970deeeda'
assert sha(Path('/usr/bin/sandbox-exec')) == json.loads((ROOT / 'compiler-wrapper-pin.json').read_text())['sha256']
assert sha(POLICY) == sha(ROOT / 'compiler-read-policy.sb')
home = SCRATCH / 'v2/semantic-home'
temp = SCRATCH / 'v2/semantic-tmp'
home.mkdir(mode=0o700, exist_ok=False)
temp.mkdir(mode=0o700, exist_ok=False)
environment = {
    'HOME': str(home), 'TMPDIR': str(temp), 'TMP': str(temp), 'TEMP': str(temp),
    'XDG_CONFIG_HOME': str(home), 'XDG_CACHE_HOME': str(home), 'XDG_DATA_HOME': str(home),
    'PATH': '/usr/bin:/bin', 'LANG': 'en_US.UTF-8', 'LC_ALL': 'C',
    'ORCA_BACKGROUND_LAUNCH': '1', 'CI': '1'
}
command = [
    '/usr/bin/sandbox-exec', '-f', str(POLICY), str(node), str(compiler),
    '--project', str(CONFIG), '--pretty', 'false', '--traceResolution'
]
save('semantic-supervisor.py', Path(__file__).read_bytes())
save('semantic-execution-inputs.json', {
    'command': command, 'environment': environment,
    'configSHA256': sha(CONFIG), 'readPolicySHA256': sha(POLICY),
    'compilerEntrypointSHA256': sha(compiler), 'nodeSHA256': sha(node),
    'supervisorSHA256': sha(Path(__file__)), 'deadlineSeconds': DEADLINE_SECONDS,
    'retainedRawStreamCapBytes': HEAD_CAP + TAIL_CAP,
    'retainedSelectedDiagnosticCapBytes': SELECTED_DIAGNOSTIC_CAP,
    'totalRetainedStreamAndSelectedDiagnosticsCapBytes': HEAD_CAP + TAIL_CAP + SELECTED_DIAGNOSTIC_CAP,
    'newOutputCapBytes': NEW_OUTPUT_CAP, 'perFileCapBytes': FILE_CAP,
    'limitation': 'Aggregate output and free-space checks are userspace monitoring, not a kernel aggregate quota; the child has an RLIMIT_FSIZE per-file ceiling and noEmit/incremental:false.'
})
launch_free = free_bytes()
assert launch_free >= BASELINE['launchThresholdBytes'], (launch_free, BASELINE['launchThresholdBytes'])
assert output_usage()[0] <= NEW_OUTPUT_CAP and output_usage()[1] <= FILE_CAP
started = time.monotonic()

def limit_child():
    resource.setrlimit(resource.RLIMIT_FSIZE, (FILE_CAP, FILE_CAP))

process = subprocess.Popen(
    command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=environment,
    start_new_session=True, preexec_fn=limit_child, cwd=CWD
)
assert process.stdout is not None
os.set_blocking(process.stdout.fileno(), False)
selector = selectors.DefaultSelector()
selector.register(process.stdout, selectors.EVENT_READ)
head = bytearray()
tail = bytearray()
pending = bytearray()
diagnostic_codes = collections.Counter()
missing_modules = collections.Counter()
selected_diagnostics = bytearray()
resolved_paths = set()
total_stream_bytes = 0
line_overflow = False
selected_overflow = False
stopped_for = None
lowest_free = launch_free
highest_new_output = 0
last_monitor = 0.0
selected_paths = set(config['files'])
relative_selected = {str(Path(path).relative_to(CWD)) for path in selected_paths}

def inspect_line(raw):
    global selected_overflow
    line = raw.decode('utf-8', errors='replace')
    match = re.search(r'error (TS\d+):', line)
    if match:
        diagnostic_codes[match.group(1)] += 1
        if any(line.startswith(path + '(') for path in relative_selected):
            if len(selected_diagnostics) + len(raw) + 1 <= SELECTED_DIAGNOSTIC_CAP:
                selected_diagnostics.extend(raw + b'\n')
            else:
                selected_overflow = True
    for match in re.finditer(r"(?:Cannot find module|Could not find a declaration file for module) '([^']+)'", line):
        missing_modules[match.group(1)] += 1
    match = re.search(r"successfully resolved to '([^']+)'", line)
    if match:
        resolved_paths.add(match.group(1))

def reap_group():
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait(timeout=2)

try:
    while selector.get_map():
        now = time.monotonic()
        if now - last_monitor >= 0.2:
            last_monitor = now
            current_free = free_bytes()
            lowest_free = min(lowest_free, current_free)
            used, largest = output_usage()
            highest_new_output = max(highest_new_output, used)
            if current_free <= BASELINE['stopThresholdBytes'] + 1024 * 1024:
                stopped_for = 'capacity_approaching_reserved_margin'
            elif used > NEW_OUTPUT_CAP or largest > FILE_CAP:
                stopped_for = 'output_budget'
            elif now - started >= DEADLINE_SECONDS:
                stopped_for = 'deadline'
            if stopped_for:
                reap_group()
                break
        for key, _ in selector.select(timeout=0.1):
            chunk = os.read(key.fd, 65536)
            if not chunk:
                selector.unregister(key.fileobj)
                continue
            total_stream_bytes += len(chunk)
            head.extend(chunk[:max(0, HEAD_CAP - len(head))])
            tail.extend(chunk)
            if len(tail) > TAIL_CAP:
                del tail[:-TAIL_CAP]
            pending.extend(chunk)
            while b'\n' in pending:
                line, _, rest = pending.partition(b'\n')
                pending = bytearray(rest)
                inspect_line(line)
            if len(pending) > 65536:
                line_overflow = True
                pending.clear()
    if pending:
        inspect_line(bytes(pending))
finally:
    reap_group()
    selector.close()
    process.stdout.close()

outside = []
unpinned = []
input_pins = {}
for value in sorted(resolved_paths):
    path = Path(value).resolve()
    if path.is_relative_to(CWD):
        if path.is_file():
            input_pins[str(path)] = sha(path)
    elif path.is_relative_to(CACHE):
        if str(path) not in pins['files']:
            unpinned.append(str(path))
        else:
            input_pins[str(path)] = pins['files'][str(path)]
    else:
        outside.append(str(path))
stream = bytes(head)
if total_stream_bytes > HEAD_CAP:
    stream += b'\n[bounded capture: prefix and suffix; middle omitted]\n' + bytes(tail)
    stream = stream[:HEAD_CAP + TAIL_CAP]
save('semantic-confined-stream.txt', stream)
save('semantic-selected-diagnostics.txt', bytes(selected_diagnostics))
save('semantic-resolved-inputs.json', input_pins)
save('semantic-confined-supervisor-result.json', {
    'exit': process.returncode, 'stoppedFor': stopped_for,
    'elapsedSeconds': time.monotonic() - started, 'launchFreeBytes': launch_free,
    'lowestFreeBytes': lowest_free, 'finalFreeBytes': free_bytes(),
    'highestNewOutputBytesObserved': highest_new_output, 'outputUsageAfterSealing': output_usage(),
    'totalStreamBytesConsumed': total_stream_bytes,
    'rawStreamBytesRetained': len(stream), 'selectedDiagnosticBytesRetained': len(selected_diagnostics),
    'streamCaptureTruncated': total_stream_bytes > len(stream),
    'lineOverflow': line_overflow, 'selectedDiagnosticsTruncated': selected_overflow,
    'diagnosticCodes': diagnostic_codes, 'missingModules': missing_modules,
    'resolvedInputsOutsideAllowedRoots': outside, 'resolvedCacheInputsNotPinnedBeforeRun': unpinned,
    'ownedProcessGroupReaped': True,
    'syntheticHomeFiles': [str(path.relative_to(home)) for path in home.rglob('*') if path.is_file()],
    'syntheticTempFiles': [str(path.relative_to(temp)) for path in temp.rglob('*') if path.is_file()],
    'qualification': 'Semantic checking attempted with real runtime types; any nonzero exit is blocked, never a clean semantic gate.'
})
print(json.dumps({
    'compilerExit': process.returncode, 'stoppedFor': stopped_for,
    'diagnosticCount': sum(diagnostic_codes.values()), 'selectedDiagnosticBytes': len(selected_diagnostics),
    'outsideAllowedRoots': outside, 'unpinnedCacheInputs': unpinned,
    'streamBytesConsumed': total_stream_bytes, 'streamBytesRetained': len(stream),
    'lowestFreeBytes': lowest_free
}, indent=2))
