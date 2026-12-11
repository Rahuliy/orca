import collections
import hashlib
import json
from pathlib import Path
import re

CWD = Path.cwd()
ROOT = Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v3-2026-12-04')
CACHE = Path('/Users/rahuliyer/Library/pnpm/store/v11/links')
roots = [
    'src/main/runtime/rpc/methods/orchestration/messaging/reply-method.ts',
    'src/main/runtime/orchestration/db/orchestration-db.ts',
    'src/main/runtime/orca-runtime.ts'
]
manifest = json.loads((CWD / 'package.json').read_text())
declared = {**manifest.get('dependencies', {}), **manifest.get('devDependencies', {})}
queue = collections.deque(roots)
parents = {path: None for path in roots}
pins = {}
externals = {}
unresolved = []
workspace = {}
for folder in [CWD / 'src/packages', CWD / 'native']:
    for path in folder.glob('*/package.json'):
        value = json.loads(path.read_text())
        workspace[value['name']] = path.parent

def source_file(path):
    candidates = [path]
    if path.suffix in ('.js', '.jsx', '.mjs', '.cjs'):
        candidates = [path.with_suffix(suffix) for suffix in ('.ts', '.tsx', '.mts', '.cts', '.d.ts')] + candidates
    if not path.suffix:
        candidates += [Path(str(path) + suffix) for suffix in ('.ts', '.tsx', '.d.ts', '.js', '.json')]
    if path.is_dir():
        candidates += [path / name for name in ('index.ts', 'index.tsx', 'index.d.ts', 'index.js')]
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved.is_relative_to(CWD) and resolved.is_file():
            return str(resolved.relative_to(CWD))
    return None

def witness(path):
    values = [path]
    while parents.get(path) is not None:
        path = parents[path]
        values.append(path)
    return list(reversed(values))

while queue:
    name = queue.popleft()
    path = CWD / name
    data = path.read_bytes()
    pins[name] = hashlib.sha256(data).hexdigest()
    if path.suffix == '.json':
        continue
    text = data.decode('utf-8', errors='strict')
    # A conservative source import inventory, not a TypeScript resolver or semantic proof.
    statements = re.findall(r"(?:\b(?:import|export)\s+(?:type\s+)?[^;]*?\bfrom\s*|\bimport\s*\(\s*|\brequire\s*\(\s*|\bimport\s*)['\"]([^'\"\n]+)['\"]", text)
    for specifier in statements:
        if specifier.startswith('node:'):
            continue
        target = None
        if specifier.startswith('.'):
            target = source_file(path.parent / specifier)
            if target is None:
                unresolved.append({'importer': name, 'specifier': specifier, 'witness': witness(name)})
        elif specifier.startswith(('@renderer/', '@/')):
            suffix = specifier.split('/', 1)[1]
            target = source_file(CWD / 'src/renderer/src' / suffix)
            if target is None:
                unresolved.append({'importer': name, 'specifier': specifier, 'witness': witness(name)})
        else:
            package = '/'.join(specifier.split('/')[:2]) if specifier.startswith('@') else specifier.split('/')[0]
            if package in workspace:
                pkgroot = workspace[package]
                value = json.loads((pkgroot / 'package.json').read_text())
                subpath = '.' if specifier == package else '.' + specifier[len(package):]
                entry = value.get('exports', {}).get(subpath) if isinstance(value.get('exports'), dict) else None
                if isinstance(entry, dict):
                    entry = entry.get('orca-source') or entry.get('types') or entry.get('import') or entry.get('default')
                entry = entry or value.get('types') or value.get('main')
                if isinstance(entry, str):
                    target = source_file(pkgroot / entry)
                if target is None:
                    unresolved.append({'importer': name, 'specifier': specifier, 'workspacePackage': str(pkgroot), 'entry': entry, 'witness': witness(name)})
            else:
                externals.setdefault(package, {'specifiers': set(), 'importer': name, 'witness': witness(name)})['specifiers'].add(specifier)
        if target and target not in parents:
            parents[target] = name
            queue.append(target)

branches = []
for name, evidence in sorted(externals.items()):
    spec = declared.get(name)
    base = CACHE / (name if name.startswith('@') else '@/' + name)
    versions = sorted(path.name for path in base.iterdir()) if base.is_dir() else []
    minimum = re.search(r'\d+\.\d+\.\d+(?:-[A-Za-z0-9.]+)?', spec or '')
    version = minimum.group(0) if minimum else None
    candidates = list((base / version).glob('*/node_modules/' + name)) if version else []
    branches.append({'package': name, 'declared': spec, 'minimumVersionLead': version,
                     'availableVersions': versions, 'candidateRoots': [str(path) for path in candidates],
                     'specifiers': sorted(evidence['specifiers']), 'importer': evidence['importer'], 'witness': evidence['witness'],
                     'state': 'unresolved-binding' if len(candidates) != 1 else 'entry-and-closure-not-yet-qualified'})

(ROOT / 'selected-source-import-pins.json').write_text(json.dumps(pins, indent=2))
(ROOT / 'selected-source-import-inventory.json').write_text(json.dumps({
    'roots': roots, 'sourceFilesInspected': len(pins), 'externalBranches': branches, 'unresolvedSourceImports': unresolved,
    'qualification': 'Conservative lexical inventory only; this is not a complete TypeScript closure or permission to run a compiler/test.'
}, indent=2))
print(json.dumps({'sourceFilesInspected': len(pins), 'externalPackages': len(branches),
                  'unresolvedSourceImports': unresolved[:12],
                  'missingOrUnspecifiedPackageBranches': [row for row in branches if not row['candidateRoots']][:12]}, indent=2))
