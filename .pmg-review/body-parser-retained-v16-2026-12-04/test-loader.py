import hashlib,importlib.util,json
from pathlib import Path
from unittest.mock import patch
B=Path(__file__).resolve().parent
P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v16-2026-12-04')
spec=importlib.util.spec_from_file_location('retained_loader',B/'retained-loader.py');loader=importlib.util.module_from_spec(spec);spec.loader.exec_module(loader)
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
command=json.loads((B/'RUN-COMMAND.json').read_bytes());pins=json.loads((B/'SOURCE-PINS.json').read_bytes());CASES=[]
review=dict(decision='approved-one-retained-body-parser-diagnostic',reviewer='synthetic-independent-reviewer',evidence='in-memory fixture only',run_command_sha256=sha(B/'RUN-COMMAND.json'),loader_sha256=sha(B/'retained-loader.py'),source_sha256=pins,runtime_pins_sha256=sha(B/'RUNTIME-PINS.json'),diagnostic_invocation_id=command['invocation_id'])
def reader(path,cap):return json.dumps(review).encode() if Path(path).name=='independent-review.json' else loader.read(path,cap)
def check(name,fn):fn();CASES.append(dict(name=name,passed=True))
def missing():
    try:loader.verified_configuration();raise AssertionError('missing independent approval accepted')
    except FileNotFoundError:pass
check('actual absent review refuses before helper execution or output markers',missing)
def valid():
    actual,bound,review_sha=loader.verified_configuration(reader=reader)
    assert actual==command and bound==pins and len(review_sha)==64
check('exact runtime/command/source review graph validates with in-memory reviewer only',valid)
for name in ['closed-prefix.py','strict-policy.py','composition.py','declaration-observation.py','preparation-budget.py']:
    def tamper(name=name):
        def changed(path,cap):return b'raise AssertionError("unverified helper executed")' if Path(path).name==name else loader.read(path,cap)
        try:loader.load(pins,reader=changed);raise AssertionError('tampered helper accepted')
        except ValueError:pass
    check('tampered '+name+' fails before helper execution',tamper)
for field in ['loader_sha256','run_command_sha256','source_sha256','runtime_pins_sha256','diagnostic_invocation_id','decision','reviewer']:
    def mismatch(field=field):
        changed=dict(review);changed[field]='wrong' if field!='reviewer' else 'orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24'
        def bad(path,cap):return json.dumps(changed).encode() if Path(path).name=='independent-review.json' else loader.read(path,cap)
        try:loader.verified_configuration(reader=bad);raise AssertionError('mismatched approval accepted')
        except ValueError:pass
    check('mismatched '+field+' review holds',mismatch)
def publication():
    loader.sync_output_ancestry()
    with patch.object(loader.os,'fsync',side_effect=OSError(5,'synthetic parent fsync')):
        try:loader.sync_output_ancestry();raise AssertionError('failed directory publication accepted')
        except OSError:pass
check('real owned report ancestry fsync and injected failure',publication)
def no_read_before_publication():
    with patch.object(loader,'verified_configuration',return_value=(command,pins,'synthetic-review')),patch.object(loader,'sync_output_ancestry',side_effect=OSError(5,'synthetic publication refusal')):
        try:loader.main();raise AssertionError('publication refusal accepted')
        except OSError:pass
    assert not Path(command['output']).exists()
check('actual main publication failure creates no diagnostic and never reads package',no_read_before_publication)
assert not(B/'independent-review.json').exists() and not Path(command['output']).exists()
print(json.dumps(dict(count=len(CASES),cases=CASES,scope='Actual verified loader/runtime pin checks and owned ancestry fsync with in-memory review/source tampering and one injected pre-input refusal only; no retained-input diagnostic, network, Worker or approval file.')))
