import errno
import hashlib
import json
import os
from pathlib import Path
import stat

SLOT_BYTES = 16384


def snapshot(roots, free_bytes):
    rows = []
    total = 0
    largest = None
    seen = {}
    duplicates = []
    uncertain = []
    for root in roots:
        root = Path(root)
        rs = root.stat()
        row = {'root': str(root), 'dev': rs.st_dev, 'inode': rs.st_ino, 'bytes': 0, 'files': 0}
        def scan_error(error):
            uncertain.append({'path': str(error.filename)[:1024], 'errno': error.errno})
        for directory, dirs, names in os.walk(root, followlinks=False, onerror=scan_error):
            dirs[:] = sorted(name for name in dirs if not Path(directory, name).is_symlink())
            for name in sorted(names):
                path = Path(directory, name)
                try:
                    info = path.lstat()
                except OSError as error:
                    uncertain.append({'path': str(path)[:1024], 'errno': error.errno})
                    continue
                if not stat.S_ISREG(info.st_mode):
                    continue
                identity = (info.st_dev, info.st_ino)
                record = {'path': str(path)[:1024], 'pathSHA256': hashlib.sha256(os.fsencode(path)).hexdigest(),
                          'bytes': info.st_size, 'dev': info.st_dev, 'inode': info.st_ino,
                          'ctimeNs': info.st_ctime_ns, 'root': str(root)}
                if identity in seen and len(duplicates) < 8:
                    duplicates.append({'first': seen[identity], 'again': record['path'], 'dev': info.st_dev, 'inode': info.st_ino})
                seen[identity] = record['path']
                total += info.st_size
                row['bytes'] += info.st_size
                row['files'] += 1
                if largest is None or info.st_size > largest['bytes']:
                    largest = record
        after = root.stat()
        if (after.st_dev, after.st_ino) != (rs.st_dev, rs.st_ino):
            uncertain.append({'path': str(root), 'reason': 'counting root identity changed'})
        rows.append(row)
    return {'usedBytes': total, 'largest': largest, 'roots': rows, 'freeBytes': free_bytes,
            'duplicateIdentities': duplicates, 'exclusions': [], 'scanUncertainty': uncertain[:8],
            'scanUncertaintyCount': len(uncertain)}


def classify(observation, extra, cumulative_cap, file_cap, floor):
    reasons = []
    if observation['scanUncertaintyCount']:
        reasons.append('scan-unknown')
    if observation['freeBytes'] <= floor:
        reasons.append('capacity')
    if observation['usedBytes'] + extra > cumulative_cap:
        reasons.append('cumulative-output')
    if observation['largest'] and observation['largest']['bytes'] > file_cap:
        reasons.append('per-file')
    return {**observation, 'reasons': reasons, 'extraBytes': extra,
            'cumulativeCapBytes': cumulative_cap, 'fileCapBytes': file_cap, 'floorBytes': floor}


class Telemetry:
    def __init__(self, path, attempt_id, input_hash):
        self.path = Path(path)
        self.attempt_id = attempt_id
        self.input_hash = input_hash
        self.generation = 0
        self.fail_writes = False
        self.fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        initial = self.encode({'state': 'unknown', 'relaunchAllowed': False, 'preEffect': True}, 0)
        for offset in [0, SLOT_BYTES]:
            self.write_all(initial, offset)
        os.fsync(self.fd)
        parent = os.open(self.path.parent, os.O_RDONLY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)

    def encode(self, observation, generation):
        data = json.dumps({'attemptId': self.attempt_id, 'inputSHA256': self.input_hash,
                           'generation': generation, 'observation': observation}, sort_keys=True).encode()
        envelope = json.dumps({'sha256': hashlib.sha256(data).hexdigest(), 'data': data.decode()}, sort_keys=True).encode()
        if len(envelope) > SLOT_BYTES:
            raise RuntimeError('telemetry slot payload exceeds pre-effect bound')
        return envelope.ljust(SLOT_BYTES, b'\0')

    def write_all(self, payload, offset):
        written = 0
        while written < len(payload):
            count = os.pwrite(self.fd, payload[written:], offset + written)
            if count <= 0:
                raise OSError(errno.EIO, 'short telemetry pwrite')
            written += count

    def observe(self, observation):
        generation = self.generation + 1
        payload = self.encode(observation, generation)
        if self.fail_writes:
            raise OSError(errno.ENOSPC, 'synthetic telemetry-write failure')
        self.write_all(payload, (generation % 2) * SLOT_BYTES)
        os.fsync(self.fd)
        self.generation = generation

    def close(self):
        os.close(self.fd)


def read_telemetry(path, attempt_id, input_hash):
    valid = []
    try:
        raw = Path(path).read_bytes()
    except OSError:
        raw = b''
    for offset in [0, SLOT_BYTES]:
        try:
            record = json.loads(raw[offset:offset + SLOT_BYTES].rstrip(b'\0'))
            data = record['data'].encode()
            if hashlib.sha256(data).hexdigest() != record['sha256']:
                continue
            parsed = json.loads(data)
            if parsed['attemptId'] == attempt_id and parsed['inputSHA256'] == input_hash:
                valid.append(parsed)
        except (ValueError, KeyError, TypeError):
            continue
    return max(valid, key=lambda value: value['generation']) if valid else {
        'attemptId': attempt_id, 'inputSHA256': input_hash,
        'observation': {'state': 'unknown', 'relaunchAllowed': False}, 'generation': -1}
