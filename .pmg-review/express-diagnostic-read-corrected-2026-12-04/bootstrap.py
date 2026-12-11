"""Trusted stdlib-only entry; root must pin this file before invoking it."""
import hashlib
import json
import os
import pathlib
import stat
import sys
import types

SELECTION_SHA = '8ba038dce34273bb5c2d173a6a3b671fb5036c417d9c7fa5ffebbb8f6730daa2'
PYTHON = '/Library/Developer/CommandLineTools/usr/bin/python3'
PLACEHOLDER = '<verified-binding-sha256>'
SOURCE_NAMES = ('transport.py', 'parser.py', 'legacy_policy.py')

def digest(data):
    return hashlib.sha256(data).hexdigest()

def read_snapshot(root, name, cap):
    fd = os.open(pathlib.Path(root) / name, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size > cap:
            raise ValueError('snapshot type/size refused: ' + name)
        chunks = []; size = 0
        while True:
            chunk = os.read(fd, min(4096, cap + 1 - size))
            if not chunk: break
            chunks.append(chunk); size += len(chunk)
            if size > cap: raise ValueError('snapshot ceiling: ' + name)
        after = os.fstat(fd)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) or size != before.st_size:
            raise ValueError('snapshot changed: ' + name)
        return b''.join(chunks)
    finally:
        os.close(fd)

def expected_command(root):
    return {'argv': [PYTHON, '-I', '-B', str(root / 'bootstrap.py'), 'transport', PLACEHOLDER],
            'parent_argv': [PYTHON, '-I', '-B', str(root / 'bootstrap.py'), 'parent'],
            'cwd': str(root), 'environment': {'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'}, 'timeout_seconds': 20}

class VerifiedBundle:
    def __init__(self, root, snapshots, review, selection, command):
        self.root = root; self.snapshots = snapshots; self.review = review
        self.selection = selection; self.command = command; self.modules = {}
        self.review_sha256 = digest(snapshots['independent-review.json'])
        self.binding = digest(json.dumps({name: digest(value) for name, value in snapshots.items()}, sort_keys=True).encode())
        self.parent_attempt_id = None

    def load(self, name):
        if name in self.modules: return self.modules[name]
        if name not in (*SOURCE_NAMES, 'run_selected.py'): raise ValueError('unselected helper')
        namespace = {'BOUND': self}
        if name == 'parser.py': namespace['legacy'] = self.load('legacy_policy.py')
        if name == 'transport.py': namespace['m'] = self.load('parser.py')
        if name == 'run_selected.py': namespace['t'] = self.load('transport.py')
        module = types.ModuleType('verified_' + name.replace('.', '_'))
        module.__file__ = str(self.root / name)
        module.__dict__.update(namespace)
        exec(compile(self.snapshots[name], module.__file__, 'exec'), module.__dict__)
        self.modules[name] = module
        return module

def verify(root, reader=read_snapshot):
    root = pathlib.Path(root).resolve()
    names = ('selection.json', 'RUN-COMMAND.json', 'independent-review.json', 'bootstrap.py', 'run_selected.py', *SOURCE_NAMES)
    snapshots = {name: reader(root, name, 8192 if name.endswith('.json') else 65536) for name in names}
    if digest(snapshots['selection.json']) != SELECTION_SHA: raise ValueError('selection changed')
    review = json.loads(snapshots['independent-review.json'])
    if review.get('decision') != 'approved-one-express-diagnostic-read' or review.get('selection_sha256') != SELECTION_SHA:
        raise ValueError('independent review unavailable')
    if review.get('source_sha256') != {name: digest(snapshots[name]) for name in SOURCE_NAMES}:
        raise ValueError('helper source mismatch')
    for field, name in [('bootstrap_sha256', 'bootstrap.py'), ('parent_sha256', 'run_selected.py'), ('run_command_sha256', 'RUN-COMMAND.json')]:
        if review.get(field) != digest(snapshots[name]): raise ValueError(field + ' mismatch')
    command = json.loads(snapshots['RUN-COMMAND.json'])
    if command != expected_command(root): raise ValueError('unselected process configuration')
    selection = json.loads(snapshots['selection.json'])
    if selection['compressed_cap'] != 32768 or selection['outer_stream_cap'] != 65536:
        raise ValueError('selected caps changed')
    return VerifiedBundle(root, snapshots, review, selection, command)

def main():
    if sys.argv[1:] == ['parent']:
        bundle = verify(pathlib.Path(__file__).resolve().parent)
        return bundle.load('run_selected.py').main()
    if len(sys.argv) == 3 and sys.argv[1] == 'transport':
        bundle = verify(pathlib.Path(__file__).resolve().parent)
        if sys.argv[2] != bundle.binding: raise ValueError('parent/child source binding changed')
        parent = json.loads(read_snapshot(bundle.root, 'parent-intent.json', 8192))
        if parent.get('binding') != bundle.binding or not parent.get('attempt_id') or parent.get('relaunch_allowed') is not False:
            raise ValueError('parent intent unavailable')
        bundle.parent_attempt_id = parent['attempt_id']
        return bundle.load('transport.py').main()
    raise ValueError('only reviewed parent or bound transport entry is supported')

if __name__ == '__main__': raise SystemExit(main())
