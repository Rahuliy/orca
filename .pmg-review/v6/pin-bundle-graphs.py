import hashlib
import gzip
import importlib.util
import json
from pathlib import Path
import re

spec = importlib.util.spec_from_file_location('controller', '.pmg-review/v6/controller.py')
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
assert c.free() >= c.LAUNCH_FREE
c.budget(1024 * 1024)
cwd = Path.cwd()
cache = Path('/Users/rahuliyer/Library/pnpm/store/v11/links')
entries = [cwd / 'src/main/native-chat/agent-session-journal' / name for name in
           ['journal-sql-worker-entry.ts', 'journal-sql-reader-entry.ts']]
builtins = set('assert assert/strict async_hooks buffer child_process cluster console constants crypto dgram diagnostics_channel dns dns/promises domain events fs fs/promises http http2 https inspector module net os path perf_hooks process punycode querystring readline readline/promises repl sqlite stream stream/consumers stream/promises stream/web string_decoder timers timers/promises tls trace_events tty url util util/types v8 vm wasi worker_threads zlib'.split())
pattern = re.compile(r'''(?:^|\n)\s*(?:import|export)\s+(?!type\b)(?:[\w\s{},*$]+?\s+from\s*)?['"]([^'"]+)['"]''')
dynamic = re.compile(r'''\b(?:import|require)\s*\(\s*['"]([^'"]+)['"]\s*\)''')
pins = {}
edges = {}
packages = {}
queue = list(entries)
missing = []

def pin(path):
    path = path.resolve()
    assert path.is_relative_to(cwd) or path.is_relative_to(cache)
    digest = c.sha(path)
    pins[str(path)] = digest
    return path

def resolve_relative(parent, name):
    base = parent / name
    candidates = [base, *[Path(str(base) + suffix) for suffix in ['.tsx', '.ts', '.jsx', '.js', '.json']],
                  *[base / ('index' + suffix) for suffix in ['.tsx', '.ts', '.jsx', '.js', '.json']]]
    if base.suffix in ['.js', '.mjs', '.cjs']:
        candidates += [base.with_suffix(suffix) for suffix in ['.ts', '.mts', '.cts']]
    present = [p.resolve() for p in candidates if p.is_file()]
    return present[0] if present else None

while queue:
    path = queue.pop()
    if str(path.resolve()) in edges:
        continue
    path = pin(path)
    if path.suffix == '.json':
        edges[str(path)] = []
        continue
    text = path.read_text()
    names = sorted(set(pattern.findall(text) + dynamic.findall(text)))
    edges[str(path)] = names
    for name in names:
        if name.startswith('node:') or name in builtins:
            continue
        if name.startswith('.'):
            target = resolve_relative(path.parent, name)
            if target:
                queue.append(target)
            else:
                missing.append({'importer': str(path), 'specifier': name})
            continue
        package_name = '/'.join(name.split('/')[:2]) if name.startswith('@') else name.split('/')[0]
        if package_name in packages:
            continue
        link = cwd / 'node_modules' / package_name
        if not link.exists():
            missing.append({'importer': str(path), 'specifier': name, 'missingRootPackage': package_name})
            continue
        root = link.resolve()
        assert root.is_relative_to(cwd) or root.is_relative_to(cache)
        packages[package_name] = str(root)
        for candidate in root.rglob('*'):
            if candidate.is_file() and not candidate.is_symlink() and 'node_modules' not in candidate.relative_to(root).parts:
                if candidate.suffix in ['.js', '.mjs', '.cjs', '.ts', '.mts', '.cts', '.json']:
                    pin(candidate)
        # Package bytes are a conservative pre-pinned superset; esbuild's actual graph must be a subset.

package_queue = [Path(value) for value in packages.values()]
visited_packages = set()
package_dependency_edges = []
while package_queue:
    package_root = package_queue.pop().resolve()
    if str(package_root) in visited_packages:
        continue
    visited_packages.add(str(package_root))
    manifest = package_root / 'package.json'
    metadata = json.loads(manifest.read_text())
    module_directory = next(parent for parent in package_root.parents if parent.name == 'node_modules')
    for name in metadata.get('dependencies', {}):
        target = module_directory / name
        package_dependency_edges.append({'from': str(package_root), 'name': name,
                                         'range': metadata['dependencies'][name],
                                         'physical': str(target.resolve()) if target.exists() else None})
        if target.exists():
            resolved = target.resolve()
            assert resolved.is_relative_to(cache)
            package_queue.append(resolved)
    for candidate in package_root.rglob('*'):
        if candidate.is_file() and not candidate.is_symlink() and 'node_modules' not in candidate.relative_to(package_root).parts:
            if candidate.suffix in ['.js', '.mjs', '.cjs', '.ts', '.mts', '.cts', '.json']:
                pin(candidate)

tool_paths = [Path('node_modules/esbuild/lib/main.js'), Path('node_modules/esbuild/lib/main.d.ts'),
              Path('node_modules/esbuild/package.json'), Path('node_modules/@esbuild/darwin-arm64/package.json'),
              Path('node_modules/@esbuild/darwin-arm64/bin/esbuild')]
for path in tool_paths:
    pin(path)
helper_paths = ['src/main/native-chat/agent-session-journal/journal-sql-worker-bundle.test-fixture.ts',
                'src/main/runtime/agent-session/records/agent-session-record-store-test-harness.ts',
                'src/main/runtime/agent-session/records/agent-session-record-store-slot.ts',
                'src/main/runtime/agent-session/installation/structured-agent-session-journal-open.ts',
                'src/main/native-chat/agent-session-journal/database/journal-sql-database.ts']
for path in helper_paths:
    pin(Path(path))
payload = {'entryPoints': [str(p) for p in entries], 'pins': pins, 'sourceEdges': [[list(pins).index(path), names] for path, names in edges.items()],
           'sourceEdgeIndex': 'Index into insertion-ordered pins keys',
           'packageSupersets': packages, 'packageDependencyEdges': package_dependency_edges, 'missingBranches': missing,
           'node': {'path': '/usr/local/bin/node', 'sha256': c.sha('/usr/local/bin/node')},
           'esbuildBinary': str(Path('node_modules/@esbuild/darwin-arm64/bin/esbuild').resolve()),
           'graphLimit': 'Conservative literal import inventory; actual esbuild metafile/onLoad graph must contain only pre-pinned bytes or preparation stops before artifact writes.',
           'helperBinding': 'JournalSqlDatabase.open supports writerPath/readerPath; the actual record-store slot location forwards these supported paths. No production resolution change.'}
encoded = json.dumps(payload, separators=(',', ':')).encode()
raw_bytes = len(encoded)
encoded = gzip.compress(encoded, mtime=0)
assert len(encoded) <= 512 * 1024, len(encoded)
c.save_new(c.SCRATCH / 'bundle-inputs-final.json.gz', encoded)
c.save_new(c.ROOT / 'graph-preflight-final.json', {'files': len(pins), 'sourceModules': len(edges),
    'packages': packages, 'missing': missing, 'inputManifestSHA256': c.sha(c.SCRATCH / 'bundle-inputs-final.json.gz'),
    'bytes': len(encoded), 'uncompressedBytes': raw_bytes, 'encoding': 'gzip deterministic mtime0', 'sourcesAndToolsHashedBeforePreparation': True})
print(json.dumps({'files': len(pins), 'sourceModules': len(edges), 'packages': packages,
                  'missingCount': len(missing), 'manifestBytes': len(encoded)}))
