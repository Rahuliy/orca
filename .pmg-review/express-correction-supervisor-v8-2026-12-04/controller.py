import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import resource
import selectors
import signal
import subprocess
import sys
import time
import uuid
import importlib.util

_telemetry_spec = importlib.util.spec_from_file_location("budget_telemetry", Path(__file__).with_name("budget-telemetry.py"))
telemetry_module = importlib.util.module_from_spec(_telemetry_spec)
_telemetry_spec.loader.exec_module(telemetry_module)
ACTIVE_TELEMETRY = None
FIRST_STOP = None
TELEMETRY_ERRORS = []
TEST_AFTER_OWNERSHIP = None
TEST_TELEMETRY_FAILURE = False

ROOT = Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v8-2026-12-04')
SCRATCH = Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action/.pmg-review/express-correction-supervisor-v8-2026-12-04')
NODE = Path('/Library/Developer/CommandLineTools/usr/bin/python3')
CHILD = SCRATCH / 'control-child.cjs'
PROFILE = SCRATCH / 'tooling.sb'
LAUNCH_FREE = 5_375_135_956
STOP_FREE = 5_308_027_092
OUTPUT_CAP = 64 * 1024 * 1024
FILE_CAP = 8 * 1024 * 1024
STREAM_CAP = 1024 * 1024
SYNTHETIC_CAPACITY_LOST = False
SYNTHETIC_FINAL_ENOSPC = False
PRIOR_OUTPUT_ROOTS = [
    Path('/Users/rahuliyer/.orca/bots/gordon/reviews') / name for name in (
        'pmg-native-fixed-action-2026-12-04',
        'pmg-native-fixed-action-correction-2026-12-04',
        'pmg-native-fixed-action-v3-2026-12-04',
        'pmg-native-fixed-action-v4-2026-12-04',
        'pmg-native-fixed-action-v5-2026-12-04',
        'pmg-native-fixed-action-v6-2026-12-04',
        'pmg-native-fixed-action-v7-2026-12-04'
    )
]

class BsdInfo(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint32) for name in [
        'flags', 'status', 'xstatus', 'pid', 'ppid', 'uid', 'gid', 'ruid', 'rgid', 'svuid', 'svgid', 'reserved'
    ]] + [('comm', ctypes.c_char * 16), ('name', ctypes.c_char * 32)] + [
        (name, ctypes.c_uint32) for name in ['nfiles', 'pgid', 'pjobc', 'tdev', 'tpgid']
    ] + [('nice', ctypes.c_int32), ('start_seconds', ctypes.c_uint64), ('start_microseconds', ctypes.c_uint64)]

assert ctypes.sizeof(BsdInfo) == 136
libproc = ctypes.CDLL('/usr/lib/libproc.dylib', use_errno=True)
libproc.proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int]
libproc.proc_pidinfo.restype = ctypes.c_int
libproc.proc_listallpids.argtypes = [ctypes.c_void_p, ctypes.c_int]
libproc.proc_listallpids.restype = ctypes.c_int

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def free():
    stat = os.statvfs(SCRATCH)
    return stat.f_bavail * stat.f_frsize

def output_roots():
    return (*PRIOR_OUTPUT_ROOTS, ROOT, Path('.pmg-review').resolve())

def measured():
    return telemetry_module.snapshot(output_roots(), free())

def usage():
    value = measured()
    return value['usedBytes'], (value['largest'] or {'bytes': 0})['bytes']

class BudgetStop(RuntimeError):
    pass

def preserve_stop(observation):
    global FIRST_STOP
    if FIRST_STOP is not None:
        return
    FIRST_STOP = observation
    if ACTIVE_TELEMETRY is not None:
        try:
            ACTIVE_TELEMETRY.observe({'state': 'stop-observed', 'relaunchAllowed': False, **observation})
        except BaseException as error:
            TELEMETRY_ERRORS.append({'type': type(error).__name__, 'errno': getattr(error, 'errno', None),
                                     'durableFallback': 'pre-effect unknown; no relaunch'})

def budget(extra=0, path=None):
    try:
        observation = telemetry_module.classify(measured(), extra, OUTPUT_CAP, FILE_CAP, STOP_FREE + 1024 * 1024)
    except BaseException as error:
        observation = {'reasons': ['scan-unknown'], 'errorType': type(error).__name__,
                       'errno': getattr(error, 'errno', None), 'extraBytes': extra}
    observation['requestedPath'] = str(path)[:1024] if path is not None else None
    if SYNTHETIC_CAPACITY_LOST:
        observation['syntheticCapacityFailure'] = True
        observation['reasons'] = list(set(observation['reasons'] + ['capacity']))
    if observation['reasons']:
        preserve_stop(observation)
        raise BudgetStop('budget stop: ' + ','.join(observation['reasons']))

def save_new(path, value):
    payload = value if isinstance(value, bytes) else json.dumps(value, sort_keys=True, indent=2).encode()
    assert len(payload) <= FILE_CAP
    budget(len(payload), path)
    if SYNTHETIC_FINAL_ENOSPC and path.name == 'receipt.json':
        raise OSError(errno.ENOSPC, 'source-free terminal persistence injection')
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(descriptor, payload)
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)

def inspect_case(case):
    try:
        inputs = json.loads((case / 'inputs.json').read_text())
        attempt_id = inputs['attemptId']
    except (OSError, ValueError, KeyError, TypeError):
        return {'state': 'unknown', 'relaunchAllowed': False, 'attemptId': None}
    terminal = case / 'receipt.json'
    unknown = {'state': 'unknown', 'relaunchAllowed': False, 'attemptId': attempt_id}
    if not terminal.is_file():
        return unknown
    try:
        receipt = json.loads(terminal.read_text())
    except (OSError, ValueError):
        return unknown
    if receipt.get('attemptId') != inputs['attemptId'] or receipt.get('inputSHA256') != sha(case / 'inputs.json'):
        return unknown
    if not receipt.get('exitAuthoritative') or receipt.get('residual') is None or receipt.get('residual'):
        return unknown
    return {**unknown, 'state': 'observed-terminal'}

def identity(pid):
    value = BsdInfo()
    ctypes.set_errno(0)
    size = libproc.proc_pidinfo(pid, 3, 0, ctypes.byref(value), ctypes.sizeof(value))
    if size != ctypes.sizeof(value):
        return None
    return {name: int(getattr(value, name)) for name in [
        'pid', 'ppid', 'uid', 'pgid', 'status', 'start_seconds', 'start_microseconds'
    ]}

def incarnation(value):
    return (value['pid'], value['uid'], value['start_seconds'], value['start_microseconds'])

def pid_parents():
    values = (ctypes.c_int * 32768)()
    count = libproc.proc_listallpids(values, ctypes.sizeof(values))
    if count <= 0 or count >= len(values):
        raise RuntimeError('native ancestry snapshot unavailable or full')
    result = {}
    for pid in values[:count]:
        if pid > 0 and (value := identity(pid)) is not None:
            result[pid] = value['ppid']
    return result

def child_limits():
    resource.setrlimit(resource.RLIMIT_FSIZE, (FILE_CAP, FILE_CAP))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

def run_case(label, mode=None, inherited_confinement=False, max_seconds=6, capacity_fault=None):
    global SYNTHETIC_CAPACITY_LOST, ACTIVE_TELEMETRY, FIRST_STOP, TELEMETRY_ERRORS
    ACTIVE_TELEMETRY = None
    FIRST_STOP = None
    TELEMETRY_ERRORS = []
    assert 0 < max_seconds <= 900
    mode = mode or label
    assert free() >= LAUNCH_FREE
    budget()
    case = ROOT / ('control-' + label)
    case.mkdir(mode=0o700, exist_ok=False)
    home = SCRATCH / (label + '-home')
    temp = SCRATCH / (label + '-tmp')
    home.mkdir(mode=0o700, exist_ok=False)
    temp.mkdir(mode=0o700, exist_ok=False)
    env = {'HOME': str(home), 'TMPDIR': str(temp), 'TMP': str(temp), 'TEMP': str(temp),
           'XDG_CONFIG_HOME': str(home), 'XDG_CACHE_HOME': str(home), 'XDG_DATA_HOME': str(home),
           'PATH': '/usr/bin:/bin', 'LANG': 'C', 'ORCA_BACKGROUND_LAUNCH': '1'}
    policy = SCRATCH / 'tooling-deny-signal.sb' if inherited_confinement else PROFILE
    argv = [str(NODE), str(CHILD), mode] if inherited_confinement else [
        '/usr/bin/sandbox-exec', '-f', str(policy), str(NODE), '-I', '-B', str(CHILD)
    ]
    inputs = {'argv': argv, 'cwd': str(Path.cwd()), 'environment': env,
              'attemptId': str(uuid.uuid4()), 'effectMayBePossible': True, 'relaunchAllowed': False,
              'durableIntentVersion': 2, 'deadlineSeconds': max_seconds,
              'telemetryBytesPreparedBeforeEffect': 2 * telemetry_module.SLOT_BYTES,
              'telemetrySHA256': sha(SCRATCH / 'budget-telemetry.py'),
              'missingOrInvalidTelemetry': 'unknown; no relaunch',
              'controllerSHA256': sha(__file__), 'childSHA256': sha(CHILD), 'profileSHA256': sha(policy),
              'inheritedConfinement': inherited_confinement,
              'runtimeSHA256': sha(NODE), 'commandSHA256': hashlib.sha256(json.dumps(argv).encode()).hexdigest()}
    save_new(case / 'inputs.json', inputs)
    input_hash = hashlib.sha256(json.dumps(inputs, sort_keys=True, indent=2).encode()).hexdigest()
    budget(2 * telemetry_module.SLOT_BYTES, case / 'budget-telemetry.bin')
    ACTIVE_TELEMETRY = telemetry_module.Telemetry(case / 'budget-telemetry.bin', inputs['attemptId'], input_hash)
    ACTIVE_TELEMETRY.fail_writes = TEST_TELEMETRY_FAILURE
    events = os.open(case / 'events.jsonl', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND, 0o600)
    stream = os.open(case / 'combined-stream.txt', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND, 0o600)
    started = time.monotonic()
    process = None
    selector = selectors.DefaultSelector()
    tracked = {}
    errors = []
    actions = []
    seen = retained = 0
    stop = None
    root_exit = None
    term_at = kill_at = None
    injected = False
    lowest_free = free()
    event_bytes = 0
    event_persistence_errors = []
    ownership_persistence_errors = []
    stream_digest = hashlib.sha256()
    event_digest = hashlib.sha256()

    def event(kind, **details):
        global SYNTHETIC_CAPACITY_LOST
        nonlocal event_bytes
        payload = (json.dumps({'event': kind, 'elapsed': time.monotonic() - started, **details}, sort_keys=True) + '\n').encode()
        if event_bytes + len(payload) > FILE_CAP:
            raise RuntimeError('event cap')
        try:
            budget(len(payload), case / 'events.jsonl')
            os.write(events, payload)
            event_digest.update(payload)
            os.fsync(events)
            event_bytes += len(payload)
        except (OSError, RuntimeError) as error:
            event_persistence_errors.append({'event': kind, 'type': type(error).__name__})
        if capacity_fault == 'after-ownership' and kind == 'ownership-persisted':
            SYNTHETIC_CAPACITY_LOST = True
        if TEST_AFTER_OWNERSHIP is not None and kind == 'ownership-persisted':
            TEST_AFTER_OWNERSHIP()

    def track():
        parents = pid_parents()
        for _ in range(8):
            added = False
            for pid, parent in parents.items():
                if pid in tracked:
                    continue
                root = process is not None and pid == process.pid
                if not root and parent not in tracked:
                    continue
                observed = identity(pid)
                if not observed or observed['uid'] != os.getuid():
                    continue
                if root:
                    if observed['ppid'] != os.getpid() or observed['pgid'] != process.pid:
                        continue
                else:
                    current_parent = identity(parent)
                    if not current_parent or incarnation(current_parent) != incarnation(tracked[parent]):
                        continue
                    if observed['ppid'] != parent:
                        continue
                tracked[pid] = observed
                try:
                    save_new(case / ('owned-' + str(pid) + '.json'), {
                        'observation': observed, 'ownership': 'direct-child' if root else 'observed-descendant',
                        'parentIncarnation': incarnation(tracked[parent]) if not root else incarnation(identity(os.getpid())),
                        'commandSHA256': inputs['commandSHA256'], 'inputSHA256': input_hash
                    })
                    event('ownership-persisted', pid=pid, incarnation=incarnation(observed), pgid=observed['pgid'])
                except (OSError, RuntimeError) as error:
                    ownership_persistence_errors.append({'pid': pid, 'type': type(error).__name__})
                added = True
            if not added:
                break

    def survivors():
        live = {}
        for pid, original in tracked.items():
            now = identity(pid)
            if now and incarnation(now) == incarnation(original) and now['status'] != 5:
                live[pid] = now
        return live

    def send_owned(sig):
        nonlocal injected
        for pid in sorted(survivors(), reverse=True):
            now = identity(pid)
            if now is None or incarnation(now) != incarnation(tracked[pid]):
                event('signal-withheld-ownership-changed', pid=pid)
                continue
            record = {'pid': pid, 'incarnation': incarnation(now), 'signal': sig.name, 'injected': False}
            event('signal-intent', **record)
            try:
                if mode == 'injected-eperm' and not injected:
                    injected = True
                    record['injected'] = True
                    raise PermissionError(errno.EPERM, 'source-free signal-denial injection')
                os.kill(pid, sig)
                record['outcome'] = 'sent'
            except ProcessLookupError:
                record['outcome'] = 'absent-at-signal'
            except PermissionError as error:
                record.update(outcome='denied', errno=error.errno)
            except OSError as error:
                record.update(outcome='unknown-error', errno=error.errno)
            actions.append(record)
            event('signal-result', **record)

    try:
        if capacity_fault == 'after-intent':
            SYNTHETIC_CAPACITY_LOST = True
        budget()
        process = subprocess.Popen(argv, cwd=Path.cwd(), env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   start_new_session=True, preexec_fn=child_limits)
        event('spawn-observed', pid=process.pid, parent=os.getpid(), identity='pending-native-observation')
        for name, pipe in [('stdout', process.stdout), ('stderr', process.stderr)]:
            os.set_blocking(pipe.fileno(), False)
            selector.register(pipe, selectors.EVENT_READ, name)
        while True:
            elapsed = time.monotonic() - started
            track()
            current_free = free()
            lowest_free = min(lowest_free, current_free)
            budget()
            if mode == 'fault' and elapsed >= 0.2:
                raise RuntimeError('source-free intentional supervisor fault')
            if current_free <= STOP_FREE + 1024 * 1024:
                stop = stop or 'capacity'
            if mode in ('timeout', 'injected-eperm', 'actual-eperm') and elapsed >= 0.4:
                stop = stop or 'deadline'
            if mode == 'cancel' and elapsed >= 0.4:
                stop = stop or 'explicit-cancel-control'
            if seen > STREAM_CAP:
                preserve_stop({**measured(), 'reasons': ['stream'], 'seenStreamBytes': seen,
                               'retainedStreamBytes': retained, 'streamCapBytes': STREAM_CAP, 'extraBytes': 0})
                stop = stop or 'stream-cap'
            root_exit = process.poll()
            if mode == 'detached' and root_exit is not None and survivors():
                stop = stop or 'owned-detached-descendants'
            if stop and term_at is None:
                event('stop-requested', reason=stop)
                send_owned(signal.SIGTERM)
                term_at = elapsed
            if term_at is not None and kill_at is None and elapsed - term_at >= 0.3:
                send_owned(signal.SIGKILL)
                kill_at = elapsed
            for key, _ in selector.select(0.025):
                chunk = os.read(key.fd, 65536)
                if not chunk:
                    selector.unregister(key.fileobj)
                    key.fileobj.close()
                else:
                    seen += len(chunk)
                    keep = chunk[:max(0, STREAM_CAP - retained)]
                    if keep:
                        budget(len(keep), case / 'combined-stream.txt')
                        os.write(stream, keep)
                        stream_digest.update(keep)
                        os.fsync(stream)
                        retained += len(keep)
            if root_exit is not None and not selector.get_map() and not survivors():
                break
            if elapsed >= max_seconds:
                stop = stop or 'control-observation-deadline'
                break
    except BaseException as error:
        errors.append({'type': type(error).__name__, 'message': str(error)[:256]})
        try:
            event('supervisor-error', error=errors[-1])
        except BaseException as recording_error:
            errors.append({'type': type(recording_error).__name__, 'message': 'error-event persistence failed'})
    finally:
        try:
            if process is not None:
                track()
                if survivors():
                    send_owned(signal.SIGKILL)
        except BaseException as error:
            errors.append({'type': type(error).__name__, 'message': str(error)[:256], 'stage': 'retirement'})
        if process is not None:
            try:
                root_exit = process.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                root_exit = None
            except BaseException as error:
                errors.append({'type': type(error).__name__, 'message': str(error)[:256], 'stage': 'wait'})
        for key in list(selector.get_map().values()):
            try:
                while chunk := os.read(key.fd, 65536):
                    seen += len(chunk)
                    keep = chunk[:max(0, STREAM_CAP - retained)]
                    if keep:
                        budget(len(keep), case / 'combined-stream.txt')
                        os.write(stream, keep)
                        stream_digest.update(keep)
                        os.fsync(stream)
                        retained += len(keep)
            except BlockingIOError:
                pass
            except BaseException as error:
                errors.append({'type': type(error).__name__, 'message': str(error)[:256], 'stage': 'final-capture'})
        residual = None
        try:
            residual = survivors()
        except BaseException as error:
            errors.append({'type': type(error).__name__, 'message': 'residual observation failed'})
        for key in list(selector.get_map().values()):
            try:
                key.fileobj.close()
            except OSError:
                pass
        selector.close()
        for descriptor in [stream, events]:
            try:
                os.fsync(descriptor)
            except OSError as error:
                errors.append({'stage': 'stream-fsync', 'type': type(error).__name__, 'errno': error.errno})
            finally:
                try:
                    os.close(descriptor)
                except OSError as error:
                    errors.append({'stage': 'stream-close', 'type': type(error).__name__, 'errno': error.errno})
        result = {'label': label, 'mode': mode, 'rootPid': process.pid if process else None,
                  'attemptId': inputs['attemptId'], 'inputSHA256': input_hash,
                  'rootExit': root_exit, 'exitAuthoritative': root_exit is not None,
                  'stopReason': stop, 'owned': tracked, 'signals': actions, 'residual': residual,
                  'errors': errors, 'seenStreamBytes': seen, 'retainedStreamBytes': retained,
                  'firstBudgetStop': FIRST_STOP, 'telemetryErrors': TELEMETRY_ERRORS,
                  'eventPersistenceErrors': event_persistence_errors,
                  'ownershipPersistenceErrors': ownership_persistence_errors,
                  'streamSHA256': stream_digest.hexdigest(), 'eventSHA256': event_digest.hexdigest(),
                  'lowestFreeBytes': lowest_free, 'elapsedSeconds': time.monotonic() - started,
                  'noGroupSignal': True, 'incarnationPrecision': 'native microsecond birth + uid + pid, with observed parent ancestry',
                  'limitations': ['Process discovery is sampled, not kernel descendant containment.',
                                  'Identity is rechecked before each per-process signal; no PID-only or group-only signal is sent.',
                                  'Aggregate/free-space monitoring is not a kernel quota.']}
        try:
            save_new(case / 'receipt.json', result)
            result['terminalPersisted'] = True
        except (OSError, RuntimeError) as error:
            result['terminalPersisted'] = False
            result['terminalPersistenceFailure'] = type(error).__name__
            result['durableRecovery'] = {'state': 'unknown', 'relaunchAllowed': False, 'attemptId': inputs['attemptId']}
        finally:
            if ACTIVE_TELEMETRY is not None:
                try:
                    ACTIVE_TELEMETRY.close()
                except OSError as error:
                    result['telemetryCloseError'] = {'errno': error.errno}
                ACTIVE_TELEMETRY = None
    return result

