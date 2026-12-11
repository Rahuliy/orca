import errno
import importlib.util
import json
import os
from pathlib import Path
import tarfile
from unittest.mock import patch

BASE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('stdio_supervisor',BASE/'stdio-supervisor.py')
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
OUT=BASE/'synthetic-state'
OUT.mkdir(mode=0o700,exist_ok=False)
results=[]
def check(name,fn):
    fn();results.append(dict(name=name,passed=True))
def identity(pid=11,ppid=1,uid=501,micro=123):
    return dict(pid=pid,ppid=ppid,uid=uid,start_seconds=100,start_microseconds=micro)
root=identity(ppid=99)
child=identity(pid=12,ppid=11)
class FakeNative:
    def __init__(self,current=child,parents=None,denied=False):
        self.current=current;self.tree=parents or {11:99,12:11};self.signals=[];self.denied=denied
    def identity(self,pid): return root if pid==11 else self.current
    def parents(self): return self.tree
    def send(self,pid,sig):
        self.signals.append((pid,sig))
        if self.denied: raise OSError(errno.EPERM,'injected native signal refusal')
def signal_case(current=child,parents=None,record=lambda _:True,denied=False):
    api=FakeNative(current,parents,denied)
    result=module.retire(child,root,api,501,99,15,record)
    return api,result
def own_signal():
    api,result=signal_case();assert api.signals==[(12,15)] and result['status']=='signal-returned'
check('fake matching UID microsecond incarnation and ancestry allow one recorded signal',own_signal)
for label,current,parents in [('birth-reuse',identity(pid=12,ppid=11,micro=124),None),('wrong-UID',identity(pid=12,ppid=11,uid=502),None),('detached',child,{11:99,12:1}),('ancestry-missing',child,{11:99}),('root-reparented',child,{11:1,12:11})]:
    def refused(current=current,parents=parents):
        api,result=signal_case(current,parents);assert not api.signals and result['status']=='withheld-ownership-unknown'
    check('fake retirement refuses '+label,refused)
def denied_signal():
    api,result=signal_case(denied=True);assert result['errno']==errno.EPERM and result['status']=='signal-unknown-or-denied'
check('fake EPERM preserves errno and never claims retirement',denied_signal)
def failed_evidence():
    api,result=signal_case(record=lambda _:False);assert not api.signals and result['status']=='withheld-evidence-failure'
check('fake persistence failure prevents signal',failed_evidence)
def journal_roundtrip():
    j=module.Journal(OUT/'roundtrip.bin',dict(attempt='synthetic-1'))
    initial=os.pread(j.fd,module.SLOT,0)
    assert j.update(dict(state='observed-terminal',exit=0))
    assert os.pread(j.fd,module.SLOT,0)==initial and os.fstat(j.fd).st_size==32768
    try:module.Journal(OUT/'roundtrip.bin',dict(attempt='second'));assert False
    except FileExistsError:pass
    j.close()
check('real synthetic filesystem exclusive pre-effect intent and bounded terminal slots',journal_roundtrip)
def write_failure():
    j=module.Journal(OUT/'write-failure.bin',dict(attempt='synthetic-2'));initial=os.pread(j.fd,module.SLOT,0)
    with patch.object(module.os,'pwrite',side_effect=OSError(errno.ENOSPC,'injected')):
        assert not j.update(dict(state='terminal',exit=0))
    assert j.failed and j.last_error['errno']==errno.ENOSPC
    assert os.pread(j.fd,module.SLOT,0)==initial and not j.update(dict(state='second attempt'))
    j.close()
check('real filesystem with injected ENOSPC retains immutable unknown and latches no relaunch',write_failure)
def fsync_failure():
    j=module.Journal(OUT/'fsync-failure.bin',dict(attempt='synthetic-3'))
    with patch.object(module.os,'fsync',side_effect=OSError(errno.EIO,'injected')):
        assert not j.update(dict(state='terminal'))
    assert j.last_error['errno']==errno.EIO;j.close()
check('injected fsync failure cannot qualify terminal',fsync_failure)
def bound_failure():
    j=module.Journal(OUT/'bound-failure.bin',dict(attempt='synthetic-4'))
    assert not j.update(dict(payload='x'*32768));assert os.fstat(j.fd).st_size==32768;j.close()
check('oversize snapshot fails before writing and preserves 32KiB bound',bound_failure)
def replace_failure():
    path=OUT/'replacement.bin';j=module.Journal(path,dict(attempt='synthetic-5'))
    path.rename(OUT/'owned-original.bin');path.write_bytes(b'foreign synthetic object')
    assert not j.update(dict(state='terminal')) and path.read_bytes()==b'foreign synthetic object';j.close()
check('replaced journal path cannot qualify or overwrite foreign target',replace_failure)
def short_write():
    j=module.Journal(OUT/'short-writes.bin',dict(attempt='synthetic-6'));actual=module.os.pwrite
    with patch.object(module.os,'pwrite',side_effect=lambda fd,data,offset:actual(fd,data[:17],offset)):
        assert j.update(dict(state='synthetic bounded short writes'))
    assert os.fstat(j.fd).st_size==32768;j.close()
check('real filesystem repeated short writes completed within fixed slot',short_write)

def make_header(prefix=b'',tail=b'',kind=tarfile.DIRTYPE):
    member=tarfile.TarInfo('express');member.type=kind
    buf=bytearray(member.tobuf(format=tarfile.USTAR_FORMAT))
    buf[345:500]=b'\0'*155;buf[345:345+len(prefix)]=prefix
    if tail:buf[476:476+len(tail)]=tail
    buf[148:156]=b' '*8
    buf[148:156]=('%06o\0 '%sum(buf)).encode()
    return bytes(buf)
def interpreted(header):return tarfile.TarInfo.frombuf(header,'utf-8','strict').name
check('synthetic standard USTAR directory',lambda:None if interpreted(make_header())=='express' else (_ for _ in ()).throw(AssertionError()))
check('synthetic post-NUL octal tail ignored by pinned stdlib',lambda:None if interpreted(make_header(tail=b'15113375750\0'*2))=='express' else (_ for _ in ()).throw(AssertionError()))
check('synthetic arbitrary hidden tail also ignored: compatibility risk',lambda:None if interpreted(make_header(tail=b'hidden-data'))=='express' else (_ for _ in ()).throw(AssertionError()))
check('synthetic meaningful prefix remains path-bearing',lambda:None if interpreted(make_header(prefix=b'../'))=='..//express' else (_ for _ in ()).throw(AssertionError()))
def checksum_refusal():
    buf=bytearray(make_header());buf[476]=49
    try:interpreted(buf);assert False
    except tarfile.InvalidHeaderError:pass
check('synthetic changed tail still participates in TAR checksum',checksum_refusal)
print(json.dumps(dict(scope='No Native constructor, subprocess, signal, process probe, network, fork, thread or IPC execution. Process/clock cases are mocks; seven 32KiB synthetic journal identities plus one replacement target retained. TAR examples are generated in memory, no retained archive reread or decompression.',cases=results)))
