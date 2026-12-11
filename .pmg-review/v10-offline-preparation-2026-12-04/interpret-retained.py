import base64
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tarfile
import zlib

ROOT = Path(__file__).resolve().parent
INPUT = ROOT.parent / 'express-diagnostic-read-corrected-2026-12-04/actual-inspection/verified-input.tgz'
OUTPUT = Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v10-2026-12-04/retained-interpretation.json')
EXPECTED_SRI = 'sKYVuV7Sv9fbPIt/442koC7+IIwK5olP1KWeD88e/idgoJqDm3JV/YUiPwkoKK92ylff2MGxSz1CSjsXelx0YA=='

def pin(path):
    path = Path(path).resolve()
    value = path.stat()
    return dict(path=str(path), bytes=value.st_size, device=value.st_dev, inode=value.st_ino,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())

assert os.statvfs(ROOT).f_bavail * os.statvfs(ROOT).f_frsize >= 5375135956
fd = os.open(INPUT, os.O_RDONLY | os.O_NOFOLLOW)
try:
    before = os.fstat(fd)
    assert stat.S_ISREG(before.st_mode)
    assert (before.st_dev, before.st_ino, before.st_size) == (16777233, 185640084, 2645)
    compressed = os.read(fd, 32769)
    assert len(compressed) == 2645 and os.read(fd, 1) == b''
    assert hashlib.sha256(compressed).hexdigest() == 'c88bbca1dc366bb28fc6da3af746c14529c303f7eb13330705f92cb190c0e8bc'
    assert base64.b64encode(hashlib.sha512(compressed).digest()).decode() == EXPECTED_SRI
    after = os.fstat(fd)
    assert (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
finally:
    os.close(fd)

# Exactly one bounded decompression, shared by every interpretation below.
decoder = zlib.decompressobj(31)
outer = decoder.decompress(compressed, 65537)
assert len(outer) <= 65536 and decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail
assert len(outer) == 12288
assert hashlib.sha256(outer).hexdigest() == '23f706b71d387f309effb90910568121f52506d1991b68df199a9fef4241374f'
header = outer[:512]
first = tarfile.TarInfo.frombuf(header, 'utf-8', 'strict')
members = []
with tarfile.open(fileobj=io.BytesIO(outer), mode='r:', encoding='utf-8', errors='strict') as archive:
    for member in archive:
        assert len(members) < 32
        members.append(dict(name=member.name, type=member.type.decode('ascii'), size=member.size,
                            offset=member.offset, dataOffset=member.offset_data, link=member.linkname,
                            sparse=member.sparse, pax=member.pax_headers))
fields = [('name',0,100),('mode',100,8),('uid',108,8),('gid',116,8),('size',124,12),('mtime',136,12),
          ('checksum',148,8),('typeflag',156,1),('linkname',157,100),('magic',257,6),('version',263,2),
          ('uname',265,32),('gname',297,32),('devmajor',329,8),('devminor',337,8),('prefix',345,155),('padding',500,12)]
prefix = header[345:500]
names = [m['name'] for m in members]
end = max(m['dataOffset'] + ((m['size']+511)//512)*512 for m in members)
checks = dict(uniqueNames=len(set(names))==len(names), relativeSafeNames=all(not n.startswith('/') and '\\' not in n and all(p not in ('..','.') for p in n.split('/') if p) for n in names),
              onlyRegularAndDirectory=all(m['type'] in ('0','5','\0') and not m['link'] and m['sparse'] is None and not m['pax'] for m in members),
              dataWithinOuter=all(m['dataOffset']+m['size']<=len(outer) for m in members),
              endOffset=end, zeroTrailerBytes=len(outer)-end, allTrailerZero=not any(outer[end:]),
              compressedCap=True, outerCap=True, allHeadersAligned=all(m['offset']%512==0 for m in members))
value = dict(status='interpretation-only; strict HOLD preserved; no admission', decompressions=1, extraction=False,
    input=dict(path=str(INPUT),device=before.st_dev,inode=before.st_ino,bytes=len(compressed),sha256=hashlib.sha256(compressed).hexdigest(),sri='sha512-'+EXPECTED_SRI),
    outer=dict(bytes=len(outer),sha256=hashlib.sha256(outer).hexdigest()),
    runtime=pin('/Library/Developer/CommandLineTools/usr/bin/python3'),tarfile=pin(tarfile.__file__),zlib=pin(zlib.__file__),
    fieldLayout=[dict(name=n,offset=o,length=l) for n,o,l in fields],
    first=dict(name=first.name,type=first.type.decode('ascii'),size=first.size,magicHex=header[257:263].hex(),versionHex=header[263:265].hex(),
               prefixFirstNul=prefix.find(b'\0'),prefixNonzeroOffsets=[345+i for i,b in enumerate(prefix) if b],
               prefixHex=prefix.hex(),byte476=header[476],byte476Hex=hex(header[476]),paddingHex=header[500:512].hex()),
    members=members,observedChecks=checks,
    contract='Python 3.9 tarfile.nts takes only bytes before the first NUL. frombuf decodes prefix[345:500] through nts and combines only a nonempty decoded prefix. Byte476 is inside prefix storage after its terminator; not meaningful prefix text to this implementation. Magic/version matches POSIX ustar, not GNU_MAGIC. Header checksum covers that byte. No producer convention inferred.',
    limits='These independent structural observations do not rerun legacy admission, prove every policy check, supply Express type closure, or change the consumed strict refusal.')
payload=json.dumps(value,sort_keys=True,indent=2).encode()
assert len(payload)<=32768
with OUTPUT.open('xb') as f:
    f.write(payload);f.flush();os.fsync(f.fileno())
directory=os.open(OUTPUT.parent,os.O_RDONLY)
try:os.fsync(directory)
finally:os.close(directory)
print(json.dumps(dict(output=str(OUTPUT),bytes=len(payload),first=value['first'],members=members,checks=checks)))
