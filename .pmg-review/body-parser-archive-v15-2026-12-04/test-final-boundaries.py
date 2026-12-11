import importlib.util,json,os
from pathlib import Path
from unittest.mock import patch
A=Path(__file__).resolve().parent
P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v15-2026-12-04')
spec=importlib.util.spec_from_file_location('bootstrap',A/'bootstrap.py');b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
sources={name:(A/name).read_bytes() for name in ('bootstrap.py','run_selected.py',*b.SOURCE_NAMES)}
review=dict(reviewer='synthetic-independent-reviewer',evidence='in-memory fixture only',decision='approved-one-body-parser-archive-diagnostic',selection_sha256=b.SELECTION_SHA,source_sha256={name:b.digest(sources[name]) for name in b.SOURCE_NAMES},bootstrap_sha256=b.digest(sources['bootstrap.py']),parent_sha256=b.digest(sources['run_selected.py']),run_command_sha256=b.digest((A/'RUN-COMMAND.json').read_bytes()),runtime_pins_sha256=b.digest((A/'RUNTIME-PINS.json').read_bytes()))
bundle=b.verify(A,reader=lambda root,name,cap:json.dumps(review).encode() if name=='independent-review.json' else b.read_snapshot(root,name,cap))
m=bundle.load('parser.py');policy=bundle.load('legacy_policy.py');capture=bundle.load('capture.py');cases=[]
def check(name,fn):fn();cases.append(dict(name=name,passed=True))
def diagnostic(offset,gnu=False):
    raw=bytearray(1536);raw[:12]=b'body-parser/';raw[156]=ord('5');raw[257:265]=b'ustar  \0' if gnu else b'ustar\x0000';raw[offset]=77
    raw[148:156]=b' '*8;raw[148:156]=('%06o\0 '%sum(raw[:512])).encode()
    try:policy.parse_verified_raw(bytes(raw),b'', 'synthetic-unreached');raise AssertionError('strict field admitted')
    except policy.Refusal as error:
        row=m.diagnose(bytes(raw),error)
        assert row['offending_absolute_byte_offset']==offset and row['header_offset']==0
        assert row['format_id']==('gnu' if gnu else 'posix-ustar')
        assert row['format_bytes_hex']==raw[257:265].hex()
        assert row['field_offset']==(500 if offset>=500 else 345) and row['field_length']==(12 if offset>=500 else 155)
for offset in [500,503,511]:check('exact header padding diagnostic '+str(offset),lambda offset=offset:diagnostic(offset))
for gnu in [False,True]:check('strict prefix tail records actual format '+str(gnu),lambda gnu=gnu:diagnostic(476,gnu))
anchor=P/'directory-sync-synthetic';anchor.mkdir(mode=0o700);parent=anchor/'parent';parent.mkdir(mode=0o700);child=parent/'child';child.mkdir(mode=0o700)
check('real owned ancestor/child publication fsync completes before effects',lambda:capture.sync_candidate(child,anchor))
def fsync_failure():
    with patch.object(capture.os,'fsync',side_effect=OSError(5,'injected candidate parent fsync')):
        try:capture.sync_candidate(child,anchor);raise AssertionError('failed directory sync accepted')
        except OSError:pass
check('candidate parent fsync error refuses without allocation or process',fsync_failure)
def before_effect():
    with patch.object(capture,'sync_candidate',side_effect=OSError(5,'injected pre-effect publication')),patch.object(capture.RECORDER.subprocess,'Popen',side_effect=AssertionError('native adapter forbidden')):
        try:capture.main();raise AssertionError('pre-effect sync failure accepted')
        except OSError:pass
    assert not(P/'archive-caller-actual').exists() and not(P/'archive-caller-actual.intent.json').exists()
    assert not(A/'parent-intent.json').exists() and not(A/'acquisition-intent.json').exists()
check('actual caller main with injected pre-effect refusal never launches or creates an intent',before_effect)
print(json.dumps(dict(count=len(cases),cases=cases,scope='Exact final parser diagnostic functions on synthetic headers and real newly owned directory fsync/faults; injected pre-effect caller refusal; no actual approval, parent, Worker or GET.')))
