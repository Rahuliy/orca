import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
from unittest.mock import patch

B=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('bound_loader',B/'retained-loader.py')
loader=importlib.util.module_from_spec(spec);spec.loader.exec_module(loader)
m=loader.load()
OUT=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v16-2026-12-04')/'synthetic-composition';OUT.mkdir(mode=0o700,exist_ok=False)
RESULTS=[]

def header(name,body=b'',kind=b'0'):
    b=bytearray(512);n=name.encode();b[:len(n)]=n
    b[100:108]=b'0000644\0';b[108:116]=b'0000000\0';b[116:124]=b'0000000\0'
    b[124:136]=('%011o\0'%len(body)).encode();b[136:148]=b'00000000000\0'
    b[156:157]=kind;b[257:265]=b'ustar\x0000';return checksum(b)
def checksum(b):
    b=bytearray(b);b[148:156]=b' '*8;b[148:156]=('%06o\0 '%sum(b)).encode();return bytes(b)
MANIFEST=json.dumps(dict(name='@types/body-parser',version='2.2.0',types='index.d.ts')).encode()
def entries():return [('body-parser',b'',b'5'),('body-parser/index.d.ts',b'export interface Request {}\n',b'0'),('body-parser/package.json',MANIFEST,b'0')]
def raw_archive(items=None):
    return b''.join(header(name,body,kind)+body+b'\0'*((-len(body))%512) for name,body,kind in (entries() if items is None else items))+b'\0'*1024
def mutate(raw,offset,value,rechecksum=True):
    raw=bytearray(raw);raw[offset:offset+len(value)]=value
    base=(offset//512)*512
    if rechecksum:raw[base:base+512]=checksum(raw[base:base+512])
    return bytes(raw)
class MemoryInput:
    def __init__(self,blob):
        self.blob=blob;self.reads=0
        self.contract=dict(device='synthetic-memory',inode='unique-fixture',bytes=len(blob),sha256=m.sha(blob),sri=m.sri(blob))
    def read(self):
        self.reads+=1
        return self.blob,dict(device='synthetic-memory',inode='unique-fixture',bytes=len(self.blob))

def run(name,raw=None,blob=None,failures=(),change=None,on_parser=None):
    source=MemoryInput(gzip.compress(raw_archive() if raw is None else raw,mtime=0) if blob is None else blob)
    if change:change(source)
    store=m.Store(OUT/name,failures)
    result=m.inspect(source,store,on_parser)
    return source,store,result
def check(name,fn):
    fn();RESULTS.append(dict(name=name,passed=True))
def hold(name,raw=None,blob=None,code=None,**kw):
    _,_,result=run(name,raw,blob,**kw)
    assert not m.success(result),result
    if code:assert code in result['observation']['diagnostic']['code'],result
    assert result['recovery']['relaunch_allowed'] is False
def accepted():
    source,store,result=run('valid')
    assert m.success(result) and result['observation']['entries']==3
    assert source.reads==2 and result['observation']['outer_sha256']==hashlib.sha256(raw_archive()).hexdigest()
    assert result['observation']['operational_admission'] is False
check('whole authenticated capped parser/checkpoints/terminal/readback diagnostic pass',accepted)

for label,raw,code in [
 ('wrong-checksum',mutate(raw_archive(),100,b'1',False),'checksum mismatch'),
 ('name-tail',mutate(raw_archive(),20,b'x'),'strict-padding-after-nul'),
 ('prefix-tail',mutate(raw_archive(),476,b'opaque-tail\0'*2),'strict-padding-after-nul'),
 ('changed-tail',mutate(raw_archive(),476,b'altered-tail'),'strict-padding-after-nul'),
 ('header-padding',mutate(raw_archive(),500,b'x'),'header-padding'),
 ('link-field',mutate(raw_archive(),157,b'other'),'link/special'),
 ('link-type',mutate(raw_archive(),156,b'2'),'link/special'),
 ('special-type',mutate(raw_archive(),156,b'6'),'link/special'),
 ('extended-type',mutate(raw_archive(),156,b'x'),'link/special'),
 ('unsafe-path',raw_archive([('body-parser/../escape',b'x',b'0')]+entries()[1:]),'path escape'),
 ('duplicate',raw_archive(entries()+[entries()[1]]),'duplicate TAR'),
 ('content-padding',mutate(raw_archive(),1024+len(entries()[1][1]),b'x',False),'nonzero entry padding'),
 ('unexpected-content',raw_archive(entries()+[('body-parser/program.js',b'x',b'0')]),'unexpected ordinary entry'),
 ('manifest-content',raw_archive(entries()[:-1]+[('body-parser/package.json',b'{}',b'0')]),'manifest provenance'),
 ('missing-declaration',raw_archive([entries()[0],entries()[2]]),'missing expected declarations'),
 ('nonempty-directory',raw_archive([('body-parser',b'x',b'5')]+entries()[1:]),'nonempty directory'),
 ('trailer',raw_archive()[:-1]+b'x','malformed TAR end'),
 ('missing-end',raw_archive()[:-1024],'missing TAR end'),
 ('unaligned',raw_archive()+b'x','unaligned outer TAR'),
 ('entry-count',raw_archive(entries()+[(f'body-parser/x{i}.d.ts',b'x',b'0') for i in range(15)]),'entry count'),
 ('outer-cap',b'x'*65537,'outer decompression ceiling')]:
    check(label,lambda label=label,raw=raw,code=code:hold(label,raw=raw,code=code))
check('compressed-cap',lambda:hold('compressed-cap',blob=b'x'*32769,code='compressed ceiling'))
check('truncated-gzip',lambda:hold('truncated-gzip',blob=gzip.compress(raw_archive())[:-3],code='gzip boundary'))
check('concatenated-gzip',lambda:hold('concatenated-gzip',blob=gzip.compress(raw_archive())+gzip.compress(b'x'),code='gzip boundary'))
check('wrong-SRI',lambda:hold('wrong-SRI',change=lambda s:s.contract.update(sri='sha512-wrong'),code='SRI mismatch'))
check('wrong-compressed-hash',lambda:hold('wrong-hash',change=lambda s:s.contract.update(sha256='0'*64),code='SRI mismatch'))
def digest_origin():
    raw=mutate(raw_archive(),476,b'opaque-tail\0'*2)
    source,_,result=run('caller-digest',raw=raw,change=lambda s:s.contract.update(outer_sha256=m.POLICY.PREFIX.OUTER_SHA256))
    assert not m.success(result) and result['observation']['outer_sha256']!=m.POLICY.PREFIX.OUTER_SHA256
    assert result['observation']['diagnostic']['header_offset']==0
check('caller-provided outer digest cannot authorize first-header exception',digest_origin)
def later_header():
    raw=mutate(raw_archive(),512+476,b'opaque-tail\0'*2)
    _,_,result=run('later-header',raw=raw)
    assert not m.success(result) and result['observation']['diagnostic']['header_offset']==512
check('later member tail stays strict',later_header)

for receipt in m.NAMES:
    for stage in ('open','write','fsync','directory-fsync','readback'):
        name=receipt.replace('.json','')+'-'+stage
        def refuse(name=name,receipt=receipt,stage=stage):
            source,store,result=run(name,failures=[receipt+':'+stage])
            assert not m.success(result) and result['recovery']['state']=='unknown'
            again=m.inspect(source,store,on_parser=lambda _:(_ for _ in ()).throw(AssertionError('relaunch')))
            assert again['recovery']['state']=='unknown'
        check(name,refuse)
def repeat_restart():
    count=[];source,store,result=run('repeat',on_parser=lambda _:count.append(1));assert m.success(result)
    again=m.inspect(source,store,on_parser=lambda _:count.append(2))
    assert again['recovery']['state']=='recorded-parser-result' and count==[1]
    restarted=m.Store(store.path)
    after=m.inspect(source,restarted,on_parser=lambda _:count.append(3))
    assert after['recovery']['state']=='unknown' and count==[1]
check('repeat receipt-only and restart without confirmed outcome HOLD, no duplicate parser',repeat_restart)
for receipt in m.NAMES:
    def absent(receipt=receipt):
        source,store,result=run('pruned-'+receipt);assert m.success(result)
        (store.path/receipt).unlink()
        assert m.recover(source,store)['state']=='unknown'
    check('absent/pruned '+receipt,absent)
for field in ('attempt_id','composition_id','contract_sha256'):
    def mismatch(field=field):
        source,store,result=run('mismatch-'+field);assert m.success(result)
        path=store.path/'outer.json';value=json.loads(path.read_bytes());value[field]='different';path.write_text(json.dumps(value))
        assert m.recover(source,store)['state']=='unknown'
    check('mismatched durable '+field,mismatch)
def artifact_changed():
    source,store,result=run('artifact-changed');assert m.success(result);source.blob+=b'x'
    assert m.recover(source,store)['state']=='unknown'
check('changed source receipt recovery holds',artifact_changed)
def receipt_symlink():
    source,store,result=run('receipt-symlink');assert m.success(result)
    path=store.path/'outer.json';path.unlink();path.symlink_to(store.path/'intent.json')
    assert m.recover(source,store)['state']=='unknown'
check('receipt no-follow refusal',receipt_symlink)
def input_file_cases():
    path=OUT/'source-free-input';path.write_bytes(b'source-free')
    info=path.stat();contract=dict(device=info.st_dev,inode=info.st_ino,bytes=11,sha256=m.sha(b'source-free'),sri=m.sri(b'source-free'))
    source=m.FileInput(path,contract);assert m.authenticated(source)[0]==b'source-free'
    linked=OUT/'source-link';linked.symlink_to(path)
    try:m.FileInput(linked,contract).read();assert False
    except OSError:pass
    changed=dict(contract,inode=info.st_ino+1)
    try:m.FileInput(path,changed).read();assert False
    except ValueError:pass
check('real source-free filesystem input identity and no-follow',input_file_cases)
def input_open_failure():
    path=OUT/'absent-input';source=m.FileInput(path,dict(device=0,inode=0,bytes=1,sha256='x',sri='x'))
    result=m.inspect(source,m.Store(OUT/'input-open-fail'))
    assert not m.success(result) and result['observation']['parser_started'] is False
check('real missing input open cannot reach parser',input_open_failure)
def short_receipt_writes():
    actual=os.write
    with patch.object(m.os,'write',side_effect=lambda fd,data:actual(fd,data[:7])):
        _,_,result=run('short-writes')
    assert m.success(result)
check('actual bounded short receipt writes complete',short_receipt_writes)
def input_short_read():
    path=OUT/'source-free-input';info=path.stat();contract=dict(device=info.st_dev,inode=info.st_ino,bytes=11,sha256=m.sha(b'source-free'),sri=m.sri(b'source-free'))
    actual=os.read
    with patch.object(m.os,'read',side_effect=lambda fd,count:actual(fd,min(count,2))):assert m.authenticated(m.FileInput(path,contract))[0]==b'source-free'
check('actual bounded short input reads complete',input_short_read)
print(json.dumps(dict(cases=RESULTS,count=len(RESULTS),scope='Whole real parser/checkpoint/receipt/recovery composition; authenticated synthetic archive bytes remain in memory through a fixture source. Real newly owned receipt files and source-free 11-byte file exercise filesystem paths. Native file source is reserved for one retained-input diagnostic. No raw archive/decompressed fixture files, network, acquisition or process mocks.') ))
