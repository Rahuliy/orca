import hashlib
import importlib.util
import json
from pathlib import Path
import re

spec = importlib.util.spec_from_file_location('controller', '.pmg-review/v5/controller.py')
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
c.budget(65536)
checkout = Path.cwd()
cache = Path('/Users/rahuliyer/Library/pnpm/store/v11/links')
lock_path = checkout / 'pnpm-lock.yaml'
lock = lock_path.read_text()
posthog = cache / '@/posthog-node/5.52.5/4515b730593e180bf40873df3ef7911a1f1842d064382bb82f1b92f7120f0182/node_modules/posthog-node'
express = cache / '@/express/5.3.0/111e276cc0f35d9613598bc7bb720eb86b54406663879da6ad972e7d2703feee/node_modules/express'

def package_entry(key):
    match = re.search(r'^  ' + re.escape(key) + r':\n(.*?)(?=^  \S|\Z)', lock, re.M | re.S)
    return match.group(0) if match else None

posthog_meta = json.loads((posthog / 'package.json').read_text())
express_meta = json.loads((express / 'package.json').read_text())
declaration = posthog / 'dist/extensions/express.d.ts'
assert "import type { Request, Response } from 'express'" in declaration.read_text()
assert posthog_meta['devDependencies']['@types/express'] == '^5.0.6'
exact_type_entries = re.findall(r"^  ['\"]?@types/express@[^\n]+", lock, re.M)
assert not exact_type_entries
candidate_directories = [cache / '@types/express', cache / '@/@types/express', checkout / 'node_modules/@types/express']
candidate_observations = [{'path': str(p), 'exists': p.exists(), 'symlink': p.is_symlink()} for p in candidate_directories]
assert not any(item['exists'] for item in candidate_observations)
prepared_pin_roots = [c.ROOT.parent / 'pmg-native-fixed-action-v3-2026-12-04' / name for name in
                     ['cache-pins-before.json', 'additional-cache-pins-00.json', 'additional-cache-pins-2-00.json', 'selected-source-import-pins.json']]
prepared_pin_roots.append(checkout / '.pmg-review/v4/resolution-only/read-inputs.json')
prepared_candidates = []
for p in prepared_pin_roots:
    value = json.loads(p.read_text())
    entries = value.get('files', value)
    prepared_candidates += [name for name in entries if isinstance(name, str) and '/node_modules/@types/express/' in name]
assert not prepared_candidates
declaration_files = [str(p.relative_to(express)) for p in express.rglob('*.d.ts')]
assert not declaration_files

manifest = {
    'authority': {'handoff': 'msg_674a0480db96', 'rootQuestion': 'msg_0553028fe6af',
                  'workerAddition': 'msg_e2104198f253', 'dispatch': 'ctx_01912711dfe3'},
    'activity': 'Read-only own lock/import/package/declaration metadata and exact authorized cache/prepared pin candidates; no import, resolution probe or lifecycle execution.',
    'authorizedPhysicalReadRoots': [str(checkout), str(cache)] + [str(p) for p in prepared_pin_roots],
    'inputs': {str(p): c.sha(p) for p in [lock_path, checkout / 'package.json', posthog / 'package.json', declaration,
                                         express / 'package.json', *prepared_pin_roots]},
    'packages': [
        {'name': 'posthog-node', 'version': posthog_meta['version'], 'physicalRoot': str(posthog),
         'ownDependencyRange': json.loads((checkout / 'package.json').read_text())['devDependencies']['posthog-node'],
         'lockPackageRecord': package_entry('posthog-node@5.52.5'),
         'requiredDeclarationImport': {'module': 'express', 'symbols': ['Request', 'Response']},
         'publishedManifestTypeDevDependency': posthog_meta['devDependencies']['@types/express'],
         'peers': posthog_meta.get('peerDependencies', {}), 'peerMetadata': posthog_meta.get('peerDependenciesMeta', {})},
        {'name': 'express', 'version': express_meta['version'], 'physicalRoot': str(express),
         'lockPackageRecord': package_entry('express@5.3.0'),
         'types': express_meta.get('types'), 'typings': express_meta.get('typings'),
         'declarationFiles': declaration_files, 'satisfiesTypeImport': False},
        {'name': '@types/express', 'qualifiedVersion': None, 'requiredRange': '^5.0.6',
         'lockSupportedResolvedVersions': exact_type_entries,
         'candidateDirectories': candidate_observations, 'preparedPinnedCandidates': prepared_candidates,
         'firstRequiredMissingEdge': 'Published Express Request/Response declarations; package manifest/declaration bytes and integrity are absent at inspected authorized candidates.'}
    ],
    'compatibility': 'Express 5.3.0 runtime and documented @types/express ^5.0.6 declaration range are evidence only; absent publisher/declaration metadata prevents exact package/peer/type compatibility or transitive closure proof.',
    'remainingEdges': 'Stopped at missing @types/express; its declaration imports and declared dependencies/peers cannot be enumerated or qualified without its real manifest/declaration bytes.',
    'smallestSeparateInputProposal': {
        'candidateVersion': '5.0.6', 'basis': 'Exact lower bound stated by the published posthog-node manifest, not a resolved lock version or qualified publisher version.',
        'stage': 'Review one version-specific publisher metadata document for @types/express@5.0.6, maximum 65536 bytes, with declared dependencies, types/exports and dist integrity/tarball identity.',
        'archiveAcquisition': False,
        'nextGate': 'Only after metadata review select its exact archive and finite declared/import edges with separate byte bounds; do not materialize this proposal.',
        'networkOrMaterializationAuthorizedHere': False
    },
    'disposition': 'HOLD strict semantics and live PMG; no aliases/configs changed and no inputs acquired.'
}
c.save_new(c.ROOT / 'express-type-metadata-manifest-final.json', manifest)
print(json.dumps({'qualifiedInput': False, 'firstMissingPackage': '@types/express ^5.0.6',
                  'lockResolvedVersion': None, 'manifestSHA256': c.sha(c.ROOT / 'express-type-metadata-manifest-final.json')}))
