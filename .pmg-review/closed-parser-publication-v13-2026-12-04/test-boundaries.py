import gzip
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import tarfile
from unittest.mock import patch

B=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('bound_loader',B/'loader.py')
loader=importlib.util.module_from_spec(spec);spec.loader.exec_module(loader);m=loader.load()
OUT=B/'boundary-synthetic';OUT.mkdir(mode=0o700,exist_ok=False)
CASES=[]
def raw(content=b'export interface Request {}\n'):
    target=io.BytesIO()
    with tarfile.open(fileobj=target,mode='w:',format=tarfile.USTAR_FORMAT) as archive:
        for name,data,kind in [('express',b'',tarfile.DIRTYPE),('express/index.d.ts',content,tarfile.REGTYPE),('express/package.json',b'{"name":"@types/express","version":"5.0.6","types":"index.d.ts"}',tarfile.REGTYPE)]:
            info=tarfile.TarInfo(name);info.size=len(data);info.type=kind;archive.addfile(info,io.BytesIO(data))
    return target.getvalue()
def tail(value,version=b'00'):
    value=bytearray(value);value[476:500]=b'15113375750\0'*2;value[263:265]=version
    value[148:156]=b' '*8;value[148:156]=('%06o\0 '%sum(value[:512])).encode();return bytes(value)
class Memory:
    def __init__(self,value):
        self.value=gzip.compress(value,mtime=0)
        self.contract=dict(device='memory',inode='synthetic',bytes=len(self.value),sha256=m.sha(self.value),sri=m.sri(self.value))
    def read(self):return self.value,dict(device='memory',inode='synthetic',bytes=len(self.value))
def setup(name,value=None):return Memory(raw() if value is None else value),m.Store(OUT/name)
def check(name,fn):fn();CASES.append(dict(name=name,passed=True))
def diagnostic():
    source,store=setup('format',tail(raw()))
    result=m.inspect(source,store);d=result['observation']['diagnostic']
    assert not m.success(result) and d['code']=='strict-padding-after-nul'
    assert d['format_id']=='posix-ustar' and d['format_bytes_hex']=='7573746172003030'
    assert (d['header_offset'],d['field_offset'],d['field_length'],d['offending_absolute_byte_offset'])==(0,345,155,476)
check('final-source exact format/field/offset first refusal',diagnostic)
def changed_member():
    source,store=setup('changed-member',tail(raw(b'changed declaration body')))
    source.contract['outer_sha256']=m.POLICY.EXACT_OUTER_SHA256
    result=m.inspect(source,store)
    assert not m.success(result) and result['observation']['outer_sha256']!=m.POLICY.EXACT_OUTER_SHA256
    assert result['observation']['diagnostic']['prefix_exception_offsets']==[]
check('changed member/digest cannot inherit exception from contract text',changed_member)
def changed_header():
    source,store=setup('changed-version',tail(raw(),b'01'));result=m.inspect(source,store)
    assert not m.success(result) and result['observation']['diagnostic']['format_id']=='other-legacy-format'
check('changed header version keeps strict prefix refusal',changed_header)
def fd_is(fd,path):
    try:a=os.fstat(fd);b=path.lstat();return (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino)
    except OSError:return False
def corrupt_readback():
    source,store=setup('corrupt-readback');actual=os.read;target=store.path/'terminal.json'
    def read(fd,size):
        data=actual(fd,size)
        return b'!'+data[1:] if data and fd_is(fd,target) else data
    with patch.object(m.os,'read',side_effect=read):result=m.inspect(source,store)
    assert not m.success(result) and store.failed and result['observation']['terminal_persisted'] is False
check('actual descriptor readback corruption holds',corrupt_readback)
for label,directory in [('file-fsync',False),('directory-fsync',True)]:
    def sync_failure(label=label,directory=directory):
        source,store=setup('actual-'+label);target=store.path/'terminal.json';actual=os.fsync
        def fsync(fd):
            if target.exists() and (stat.S_ISDIR(os.fstat(fd).st_mode) if directory else fd_is(fd,target)):raise OSError(5,'synthetic native fsync failure')
            return actual(fd)
        with patch.object(m.os,'fsync',side_effect=fsync):result=m.inspect(source,store)
        assert not m.success(result) and store.failed
        reopened=m.Store(store.path);assert m.inspect(source,reopened)['recovery']['state']=='unknown'
    check('actual filesystem '+label+' error cannot become recovered success',sync_failure)
def foreign_terminal():
    source,store=setup('foreign-terminal');target=store.path/'terminal.json'
    result=m.inspect(source,store,on_parser=lambda _:target.write_bytes(b'foreign synthetic receipt'))
    assert target.read_bytes()==b'foreign synthetic receipt' and not m.success(result)
check('exclusive terminal open preserves existing foreign target',foreign_terminal)
def zero_write():
    source,store=setup('zero-write');actual=os.write;target=store.path/'terminal.json'
    with patch.object(m.os,'write',side_effect=lambda fd,data:0 if fd_is(fd,target) else actual(fd,data)):
        result=m.inspect(source,store)
    assert not m.success(result) and store.failed and target.stat().st_size==0
check('zero receipt write preserves unknown and bounded partial',zero_write)
def transient_intent_failure():
    source,store=setup('transient-intent');store.failures.add('intent.json:open');calls=[]
    first=m.inspect(source,store,on_parser=lambda _:calls.append(1));store.failures.clear()
    second=m.inspect(source,store,on_parser=lambda _:calls.append(2))
    assert not m.success(first) and second['recovery']['state']=='unknown' and calls==[]
    assert not (store.path/'intent.json').exists()
check('failed missing intent never rearms after transient fault clears',transient_intent_failure)
def cap_before_intent():
    source,store=setup('intent-cap');source.contract['oversize']='x'*5000
    result=m.inspect(source,store);source.contract.pop('oversize')
    again=m.inspect(source,store,on_parser=lambda _:(_ for _ in ()).throw(AssertionError('relaunch')))
    assert not m.success(result) and again['recovery']['state']=='unknown'
check('receipt size refusal cannot rearm',cap_before_intent)
def final_terminal_tamper():
    source,store=setup('terminal-tamper');result=m.inspect(source,store);assert m.success(result)
    path=store.path/'terminal.json';value=json.loads(path.read_bytes());value['attempt_id']='mismatched';path.write_text(json.dumps(value))
    assert m.recover(source,store)['state']=='unknown'
check('terminal identity/hash tampering holds',final_terminal_tamper)
def final_repeat():
    source,store=setup('final-repeat');calls=[]
    result=m.inspect(source,store,on_parser=lambda _:calls.append(1));assert m.success(result)
    assert m.inspect(source,store,on_parser=lambda _:calls.append(2))['recovery']['state']=='recorded-parser-result'
    assert m.inspect(source,m.Store(store.path),on_parser=lambda _:calls.append(3))['recovery']['state']=='unknown'
    assert calls==[1]
check('final-source confirmed repeat and unconfirmed restart do not parse again',final_repeat)
print(json.dumps(dict(cases=CASES,count=len(CASES),scope='Final-source full composition; in-memory generated archives, real newly owned receipt filesystem, injected syscall errors/readback corruption, no archive copies or native operational effects.')))
