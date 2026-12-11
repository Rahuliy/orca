import base64
import hashlib
import json
import os
from pathlib import Path
import stat
import types
import zlib

B=Path(__file__).resolve().parent
P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v12-2026-12-04')
INPUT=B.parent/'express-diagnostic-read-corrected-2026-12-04/actual-inspection/verified-input.tgz'
OUTER='23f706b71d387f309effb90910568121f52506d1991b68df199a9fef4241374f'
SRI='sha512-sKYVuV7Sv9fbPIt/442koC7+IIwK5olP1KWeD88e/idgoJqDm3JV/YUiPwkoKK92ylff2MGxSz1CSjsXelx0YA=='
def save(path,value):
    data=value if isinstance(value,bytes) else json.dumps(value,indent=2,sort_keys=True).encode()
    assert len(data)<65536
    with path.open('xb') as file:file.write(data);file.flush();os.fsync(file.fileno())
    fd=os.open(path.parent,os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)
assert os.statvfs(B).f_bavail*os.statvfs(B).f_frsize>=5375135956
fd=os.open(INPUT,os.O_RDONLY|os.O_NOFOLLOW)
try:
    before=os.fstat(fd);assert stat.S_ISREG(before.st_mode)
    assert (before.st_dev,before.st_ino,before.st_size)==(16777233,185640084,2645)
    compressed=os.read(fd,32769);assert len(compressed)==2645 and os.read(fd,1)==b''
    assert hashlib.sha256(compressed).hexdigest()=='c88bbca1dc366bb28fc6da3af746c14529c303f7eb13330705f92cb190c0e8bc'
    assert 'sha512-'+base64.b64encode(hashlib.sha512(compressed).digest()).decode()==SRI
    after=os.fstat(fd);current=INPUT.lstat()
    for info in (after,current):
        assert stat.S_ISREG(info.st_mode) and (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns)==(before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)
finally:os.close(fd)
inflate=zlib.decompressobj(31);raw=inflate.decompress(compressed,65537)
assert len(raw)==12288 and inflate.eof and not inflate.unused_data and not inflate.unconsumed_tail
assert hashlib.sha256(raw).hexdigest()==OUTER
offset=0;fields=[];names=set()
while raw[offset:offset+512]!=b'\0'*512:
    header=raw[offset:offset+512];assert len(header)==512 and len(fields)<5
    checksum=int(header[148:156].strip(b'\0 '),8)
    assert checksum==sum(header[:148])+8*32+sum(header[156:])
    name=header[:100].split(b'\0',1)[0].decode('utf8','strict');kind=header[156:157].decode('ascii')
    size=int(header[124:136].strip(b'\0 ') or b'0',8);prefix=header[345:500];nul=prefix.find(b'\0')
    assert name not in names;names.add(name)
    assert header[257:265]==b'ustar\x0000' and not any(header[500:512])
    assert kind in ('0','5') and not any(header[157:257])
    assert not name.startswith('/') and '\\' not in name and ':' not in name and all(x not in ('','..','.') for x in name.rstrip('/').split('/'))
    padded=((size+511)//512)*512
    assert offset+512+padded<=len(raw) and not any(raw[offset+512+size:offset+512+padded])
    assert kind!='5' or size==0
    fields.append(dict(header_offset=offset,header_sha256=hashlib.sha256(header).hexdigest(),member_name=name,type=kind,size=size,
        magic_version_hex=header[257:265].hex(),field_offset=offset+345,field_length=155,prefix_hex=prefix.hex(),
        prefix_sha256=hashlib.sha256(prefix).hexdigest(),first_nul=nul,decoded_prefix=prefix[:nul].decode('utf8'),
        nonzero_absolute_offsets=[offset+345+i for i,x in enumerate(prefix) if x],tail_hex=prefix[nul+1:].hex()))
    offset+=512+padded
assert len(fields)==5 and len(raw)-offset==1024 and not any(raw[offset:])
save(P/'prefix-map.json',dict(input=dict(path=str(INPUT),device=before.st_dev,inode=before.st_ino,bytes=len(compressed),sha256=hashlib.sha256(compressed).hexdigest(),sri=SRI),
    outer=dict(bytes=len(raw),sha256=OUTER),decompressions=1,headers=fields,endOffset=offset,
    checks='All five checksums, aligned member bounds, observed relative paths/types/no links/duplicates, content/header padding and zero trailer checked in memory; no declaration/package admission or type closure.',
    currentPolicyStatus='v9/v11 HOLD unchanged; proposal only'))
closed=[{key:row[key] for key in ('header_offset','header_sha256','member_name','type','size','magic_version_hex','field_offset','field_length','prefix_hex')} for row in fields]
source='''"""Closed inactive proposal only; not a parser, importer or admission authority."""
import hashlib
OUTER_SHA256 = %r
FIELDS = %r
def selected_prefix_fields(raw):
    if len(raw)!=12288 or len(raw)>65536 or hashlib.sha256(raw).hexdigest()!=OUTER_SHA256:
        raise ValueError('unselected outer bytes; HOLD')
    result={}
    for selected in FIELDS:
        base=selected['header_offset'];header=raw[base:base+512]
        if (hashlib.sha256(header).hexdigest()!=selected['header_sha256'] or
            header[257:265].hex()!=selected['magic_version_hex'] or
            header[:100].split(b'\\0',1)[0].decode('utf8','strict')!=selected['member_name'] or
            header[156:157].decode('ascii')!=selected['type'] or
            int(header[124:136].strip(b'\\0 ') or b'0',8)!=selected['size'] or
            header[345:500].hex()!=selected['prefix_hex']):
            raise ValueError('header/member/field identity mismatch; HOLD')
        prefix=header[345:500]
        if prefix[0]!=0:raise ValueError('meaningful prefix not selected; HOLD')
        result[base]=''
    if len(result)!=5:raise ValueError('closed field set mismatch; HOLD')
    return result
'''%(OUTER,closed)
save(B/'closed-prefix-proposal.py',source.encode())
module=types.ModuleType('closed_prefix_proposal');exec(compile(source,str(B/'closed-prefix-proposal.py'),'exec'),module.__dict__)
tests=[]
def check(name,fn):fn();tests.append(dict(name=name,passed=True))
def positive():assert module.selected_prefix_fields(raw)=={row['header_offset']:'' for row in fields}
check('exact authenticated outer maps the closed five observed fields',positive)
def reject(value):
    try:module.selected_prefix_fields(value);assert False
    except ValueError:pass
for row in fields:
    for label,relative in [('name',0),('type',156),('prefix-first-byte',345),('prefix-tail',476),('header-padding',500)]:
        def change(row=row,relative=relative):
            altered=bytearray(raw);altered[row['header_offset']+relative]^=1;reject(altered)
        check(f"changed header {row['header_offset']} {label}",change)
for name,value in [('changed member content',raw[:1024]+bytes([raw[1024]^1])+raw[1025:]),('short outer',raw[:-512]),('outer cap',raw+b'x'*65537),('trailing boundary',raw[:-1]+b'x')]:
    check(name,lambda value=value:reject(value))
def caller_digest():
    try:module.selected_prefix_fields(raw,outer_sha256=OUTER);assert False
    except TypeError:pass
check('no caller-provided digest authority parameter',caller_digest)
save(P/'prefix-proposal-tests.json',dict(cases=tests,count=len(tests),scope='Same in-memory verified outer and mutations; no extra decompression, parser/admission or package materialization',sourceSHA256=hashlib.sha256(source.encode()).hexdigest()))
print(json.dumps(dict(headers=[dict(offset=x['header_offset'],name=x['member_name'],type=x['type'],field=x['field_offset'],firstNul=x['first_nul']) for x in fields],tests=len(tests),sourceSHA256=hashlib.sha256(source.encode()).hexdigest())))
