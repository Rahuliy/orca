import hashlib
import json
import os
from pathlib import Path
import re
import sys

CWD = Path.cwd()
ROOT = Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v3-2026-12-04')
CACHE = Path('/Users/rahuliyer/Library/pnpm/store/v11/links')
manifest = json.loads((CWD / 'package.json').read_text())
tag = sys.argv[1] if len(sys.argv) > 1 else ''
declared = {**manifest.get('dependencies', {}), **manifest.get('devDependencies', {})}
inventory = json.loads((ROOT / 'selected-source-import-inventory.json').read_text())
names = {row['package'] for row in inventory['externalBranches'] if row['package'] in declared}
names |= {name for name in declared if name.startswith('@types/')}
names |= {'remark-math'}
patches = json.loads((ROOT / 'cache-patch-compatibility.json').read_text())
bad = {row['path'] for row in patches if row['exit'] != 0}
good = {row['path'] for row in patches if row['exit'] == 0}
old = json.loads((ROOT / 'cache-pins-before.json').read_text())
selected = {}
branches = []
missing = []

def minimum(spec):
    match = re.search(r'\d+\.\d+\.\d+(?:-[A-Za-z0-9.]+)?', spec)
    return match.group(0) if match else None

def package_node_modules(path, name):
    return path.parent.parent if name.startswith('@') else path.parent

for name in sorted(names):
    version = minimum(declared[name])
    base = CACHE / (name if name.startswith('@') else '@/' + name) / str(version)
    candidates = list(base.glob('*/node_modules/' + name))
    rankings = []
    for candidate in candidates:
        if str(candidate) in bad:
            continue
        value = json.loads((candidate / 'package.json').read_text())
        nm = package_node_modules(candidate, name)
        direct_missing = [dependency for dependency in value.get('dependencies', {}) if not (nm / dependency / 'package.json').is_file()]
        if direct_missing and name != '@types/hast':
            continue
        score = 0
        bindings = {}
        for dependency in {**value.get('dependencies', {}), **value.get('peerDependencies', {})}:
            linked = nm / dependency
            if (linked / 'package.json').is_file():
                real = linked.resolve()
                if not real.is_relative_to(CACHE):
                    raise RuntimeError('cache dependency escaped authorized root')
                linked_version = json.loads((real / 'package.json').read_text())['version']
                bindings[dependency] = {'path': str(real), 'version': linked_version}
                if dependency in declared and linked_version == minimum(declared[dependency]):
                    score += 1
        rankings.append((score, str(candidate), bindings))
    if not rankings:
        missing.append({'name': name, 'specifier': declared[name], 'versionLead': version, 'candidates': [str(path) for path in candidates]})
        continue
    rankings.sort(key=lambda row: (-row[0], row[1]))
    chosen = rankings[0]
    selected[name] = chosen[1]
    branches.append({'name': name, 'specifier': declared[name], 'selected': chosen[1], 'reason': 'exact declared version lead; patched candidates filtered; maximum exact root dependency affinity, then stable path order',
                     'alternatives': [{'rootAffinity': score, 'path': path, 'bindings': bindings} for score, path, bindings in rankings],
                     'qualification': 'Binding proposal only; dependency/peer ranges and actual resolution remain to qualify.'})

# Hoisted type-only imports used by the source are bound to the selected remark parser's real cache graph.
if 'remark-parse' in selected:
    package = Path(selected['remark-parse'])
    nm = package.parent
    linked = nm / 'mdast-util-from-markdown'
    if (linked / 'package.json').is_file():
        selected['mdast-util-from-markdown'] = str(linked.resolve())
        mdast_nm = linked.resolve().parent
        for name in ['micromark-util-types', 'vfile']:
            candidates = [mdast_nm / name, nm / name]
            for path in candidates:
                if (path / 'package.json').is_file():
                    selected[name] = str(path.resolve())
                    break
if 'vfile' not in selected and 'remark-rehype' in selected:
    linked = Path(selected['remark-rehype']).parent / 'vfile'
    if (linked / 'package.json').is_file():
        selected['vfile'] = str(linked.resolve())
unist = list((CACHE / '@types/unist/3.0.3').glob('*/node_modules/@types/unist'))
if len(unist) == 1:
    selected['@types/unist'] = str(unist[0])

queue = [Path(path) for path in selected.values()]
seen = set()
pins = {}
package_records = []
absent = []
while queue:
    package = queue.pop().resolve()
    if str(package) in seen:
        continue
    if not package.is_relative_to(CACHE):
        raise RuntimeError('outside-cache package input')
    seen.add(str(package))
    data = (package / 'package.json').read_bytes()
    value = json.loads(data)
    nm = package_node_modules(package, value['name'])
    bindings = {}
    for kind in ['dependencies', 'optionalDependencies', 'peerDependencies']:
        for name, spec in value.get(kind, {}).items():
            target = nm / name
            optional = kind == 'optionalDependencies' or (kind == 'peerDependencies' and value.get('peerDependenciesMeta', {}).get(name, {}).get('optional') is True)
            if (target / 'package.json').is_file():
                real = target.resolve()
                bindings[name] = {'kind': kind, 'specifier': spec, 'path': str(real), 'optional': optional}
                queue.append(real)
            else:
                absent.append({'package': str(package), 'dependency': name, 'kind': kind, 'specifier': spec, 'optional': optional})
    package_records.append({'path': str(package), 'name': value['name'], 'version': value['version'], 'manifestSHA256': hashlib.sha256(data).hexdigest(),
                            'exports': value.get('exports'), 'types': value.get('types') or value.get('typings'), 'main': value.get('main'), 'bindings': bindings})
    # Pin executable/type source plus manifests, not Electron's application binary or unrelated media.
    for folder, dirs, files in os.walk(package):
        dirs[:] = [name for name in dirs if name != 'node_modules' and not Path(folder, name).is_symlink() and not name.endswith('.app')]
        for name in files:
            file = Path(folder, name)
            if file.suffix in ('.js', '.cjs', '.mjs', '.ts', '.cts', '.mts', '.json', '.node', '.wasm') or name in ('path.txt',):
                real = file.resolve()
                if not real.is_relative_to(CACHE):
                    raise RuntimeError('package file escaped cache')
                if real.is_file():
                    pins[str(real)] = hashlib.sha256(real.read_bytes()).hexdigest()

report = {'selectedRootAliases': selected, 'branches': branches, 'missingRootBindings': missing, 'absentDependencies': absent,
          'packages': package_records, 'qualification': 'Source/type bytes pinned; compatibility and resolution are not yet a complete closure proof.'}
(ROOT / f'cache-selection-plan{tag}.json').write_text(json.dumps(report, indent=2))
rows = list(sorted(pins.items()))
for index in range(0, len(rows), 15000):
    (ROOT / f'additional-cache-pins{tag}-{index//15000:02d}.json').write_text(json.dumps(dict(rows[index:index+15000]), indent=2))
print(json.dumps({'selectedRootAliases': len(selected), 'packages': len(seen), 'pinnedFiles': len(pins),
                  'missingRootBindings': missing, 'absentRequired': [row for row in absent if not row['optional']]}, indent=2))
