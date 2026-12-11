import hashlib,json,os,stat,types
from pathlib import Path
B=Path(__file__).resolve().parent
P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v14-2026-12-04')
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
pins=json.loads((B/'ENTRY-PINS.json').read_bytes())
expected={'load-snapshots.py','SOURCE-PINS.json','METADATA-SELECTION.json','directory-publication.py','durable-recorder.py','metadata-core.py','metadata-store.py','worker-controller.py','worker-caller.py'}
assert set(pins)==expected
snapshots={name:(B/name).read_bytes() for name in pins}
for name,data in snapshots.items():assert hashlib.sha256(data).hexdigest()==pins[name]
loader=types.ModuleType('snapshot_loader');loader.__file__=str(B/'load-snapshots.py')
exec(compile(snapshots['load-snapshots.py'],loader.__file__,'exec'),loader.__dict__)
modules=loader.load(snapshots,json.loads(snapshots['SOURCE-PINS.json']))
selection=json.loads(snapshots['METADATA-SELECTION.json'])
assert selection['url']==modules['core'].URL and selection['cap']==262144
local=P/'local-metadata.json';assert sha(local)==selection['localEvidenceSHA256']
assert json.loads(local.read_bytes())['conditionalRequestNeeded'] is True
assert sha('/Users/rahuliyer/Library/pnpm/store/v11/index.db')==selection['cacheIndexSHA256']
assert sha('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action/pnpm-lock.yaml')==selection['lockSHA256']
assert sha('/private/etc/ssl/cert.pem')==selection['caSHA256']
assert sha('/Library/Developer/CommandLineTools/usr/bin/python3')==selection['pythonSHA256']
assert not (P/'metadata-actual').exists() and not (P/'metadata-actual.intent.json').exists()
modules['recorder'].resource_guard(524288)
intent=dict(invocationId=selection['attemptId'],selectionSHA256=sha(B/'METADATA-SELECTION.json'),sourcePinsSHA256=sha(B/'SOURCE-PINS.json'),url=selection['url'],method='GET',responseCap=262144,retries=False,redirects=False,credentials=False,proxy=False)
store=modules['store'].Store(P/'metadata-actual',intent,sha(B/'metadata-core.py'),sha(B/'METADATA-SELECTION.json'))
try:
    try:result=modules['core'].run_actual(store)
    except BaseException as error:
        result=dict(state='unknown',requests=0,relaunchAllowed=False,error=dict(name=type(error).__name__,message=str(error)[:512]))
        try:store.finish(result)
        except BaseException:pass
    print(json.dumps(result))
    raise SystemExit(0 if result['state']=='publisher-metadata-candidate-only' else 1)
finally:store.close()
