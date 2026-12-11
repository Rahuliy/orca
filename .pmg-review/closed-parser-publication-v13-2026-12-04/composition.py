import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import stat
import uuid
import zlib

if 'POLICY' not in globals() or 'COMPOSITION_ID' not in globals():
    raise ValueError('verified snapshot loader required')
COMPRESSED_CAP=32768
OUTER_CAP=65536
RECEIPT_CAP=4096
NAMES=('intent.json','verified-input.json','outer.json','terminal.json')

def sha(value):return hashlib.sha256(value).hexdigest()
def sri(value):return 'sha512-'+base64.b64encode(hashlib.sha512(value).digest()).decode()
def encode(value):return json.dumps(value,sort_keys=True,separators=(',',':')).encode()

def budget(extra=0):
    workspace=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action')
    reports=Path('/Users/rahuliyer/.orca/bots/gordon/reviews')
    roots=[reports/'pmg-native-fixed-action-2026-12-04',reports/'pmg-native-fixed-action-correction-2026-12-04']+[reports/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,14)]+[workspace/'.pmg-review']
    def sizes(selected):
        return [info.st_size for root in selected for directory,_,files in os.walk(root,followlinks=False)
                for name in files for info in [(Path(directory)/name).lstat()] if stat.S_ISREG(info.st_mode)]
    values=sizes(roots)
    standalone=sum((reports/name).stat().st_size for name in ('pmg-v10-stdio-independent-review-2026-12-04.md','pmg-v12-root-review-2026-12-04.md'))
    own=sizes([reports/'pmg-native-fixed-action-v13-2026-12-04',workspace/'.pmg-review/closed-parser-publication-v13-2026-12-04'])
    v=os.statvfs(workspace);free=v.f_bavail*v.f_frsize
    if free<5375135956 or sum(values)+standalone+extra+8388608>67108864 or max(values,default=0)>8388608 or sum(own)+extra>2097152:
        raise RuntimeError('resource guard HOLD')
    return dict(free=free,cumulative=sum(values)+standalone,successor=sum(own))

def read_cap(fd,cap):
    chunks=[];size=0
    while True:
        part=os.read(fd,min(4096,cap+1-size))
        if not part:break
        chunks.append(part);size+=len(part)
        if size>cap:raise ValueError('bounded read ceiling')
    return b''.join(chunks)

class FileInput:
    def __init__(self,path,contract):self.path=Path(path);self.contract=dict(contract)
    def read(self):
        fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            before=os.fstat(fd)
            expected=(self.contract['device'],self.contract['inode'],self.contract['bytes'])
            if not stat.S_ISREG(before.st_mode) or (before.st_dev,before.st_ino,before.st_size)!=expected:
                raise ValueError('input identity/length mismatch')
            blob=read_cap(fd,COMPRESSED_CAP)
            after=os.fstat(fd);current=self.path.lstat()
            for info in (after,current):
                if not stat.S_ISREG(info.st_mode) or (info.st_dev,info.st_ino,info.st_size)!=expected or info.st_mtime_ns!=before.st_mtime_ns:
                    raise ValueError('input changed during readback')
            return blob,dict(device=before.st_dev,inode=before.st_ino,bytes=before.st_size,path=str(self.path))
        finally:os.close(fd)

class Store:
    def __init__(self,path,failures=()):
        self.path=Path(path);self.failures=set(failures);self.failed=False;self.confirmed=None
        budget(4096)
        try:
            self.path.mkdir(mode=0o700,exist_ok=False);self.new=True
            fd=os.open(self.path.parent,os.O_RDONLY|os.O_NOFOLLOW)
            try:os.fsync(fd)
            finally:os.close(fd)
        except FileExistsError:self.new=False
        except BaseException:self.failed=True;raise
    def fault(self,stage):
        if stage in self.failures:raise OSError('injected '+stage)
    def write(self,name,value):
        if name not in NAMES:raise ValueError('unselected receipt name')
        data=encode(value)
        if len(data)>RECEIPT_CAP:self.failed=True;raise ValueError('receipt cap')
        fd=None
        try:
            self.fault(name+':open');budget(len(data))
            fd=os.open(self.path/name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            identity=os.fstat(fd)
            self.fault(name+':write')
            done=0
            while done<len(data):
                count=os.write(fd,data[done:])
                if count<=0:raise OSError('short receipt write')
                done+=count
            self.fault(name+':fsync');os.fsync(fd)
            directory=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW)
            try:self.fault(name+':directory-fsync');os.fsync(directory)
            finally:os.close(directory)
            self.fault(name+':readback');os.lseek(fd,0,os.SEEK_SET)
            saved=read_cap(fd,RECEIPT_CAP);current=(self.path/name).lstat()
            if saved!=data or not stat.S_ISREG(current.st_mode) or (current.st_dev,current.st_ino)!=(identity.st_dev,identity.st_ino):
                raise ValueError('receipt identity/readback mismatch')
            return sha(data)
        except BaseException:self.failed=True;raise
        finally:
            if fd is not None:os.close(fd)
    def read(self,name):
        if name not in NAMES:raise ValueError('unselected receipt name')
        self.fault(name+':read')
        fd=os.open(self.path/name,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            before=os.fstat(fd)
            if not stat.S_ISREG(before.st_mode):raise ValueError('receipt not regular')
            data=read_cap(fd,RECEIPT_CAP);after=os.fstat(fd);current=(self.path/name).lstat()
            if (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns):raise ValueError('receipt changed')
            if not stat.S_ISREG(current.st_mode) or (before.st_dev,before.st_ino)!=(current.st_dev,current.st_ino):raise ValueError('receipt path replaced')
            return json.loads(data),sha(data)
        finally:os.close(fd)

def authenticated(source):
    blob,identity=source.read()
    if len(blob)>COMPRESSED_CAP:raise ValueError('compressed ceiling')
    contract=source.contract
    if len(blob)!=contract['bytes'] or sha(blob)!=contract['sha256'] or not hmac.compare_digest(sri(blob),contract['sri']):
        raise ValueError('input hash/length/SRI mismatch')
    for name in ('device','inode','bytes'):
        if identity.get(name)!=contract.get(name):raise ValueError('authenticated input identity mismatch')
    return blob,identity

def recover(source,store):
    unknown=dict(state='unknown',relaunch_allowed=False,operational_admission=False)
    try:
        # A visible valid file cannot establish that a failed fsync returned successfully.
        # A restart without the original confirmed runtime outcome conservatively holds.
        if store.failed or store.confirmed is None:return unknown
        intent,_=store.read('intent.json');terminal,terminal_hash=store.read('terminal.json')
        if terminal_hash!=store.confirmed['terminal_hash']:return unknown
        for field in ('attempt_id','composition_id','contract_sha256'):
            if terminal[field]!=intent[field] or terminal[field]!=store.confirmed[field]:return unknown
        if intent['composition_id']!=COMPOSITION_ID or intent['contract_sha256']!=sha(encode(source.contract)):return unknown
        blob,identity=authenticated(source)
        verified,_=store.read('verified-input.json')
        for field in ('attempt_id','composition_id','contract_sha256'):
            if verified[field]!=intent[field]:return unknown
        if verified['sha256']!=sha(blob) or verified['identity']!=identity or verified['sri']!=sri(blob):return unknown
        if terminal['parser_started']:
            outer,_=store.read('outer.json')
            for field in ('attempt_id','composition_id','contract_sha256'):
                if outer[field]!=intent[field]:return unknown
            if outer['sha256']!=terminal['outer_sha256'] or outer['bytes']!=terminal['outer_bytes']:return unknown
        return dict(state='recorded-parser-result' if terminal['state']=='diagnostic-pass' else 'recorded-hold',
                    attempt_id=intent['attempt_id'],terminal_sha256=terminal_hash,relaunch_allowed=False,operational_admission=False)
    except (OSError,ValueError,KeyError,TypeError):return unknown

def success(result):
    return (result['observation'].get('state')=='diagnostic-pass' and result['observation'].get('terminal_persisted') is True
            and result['recovery'].get('state')=='recorded-parser-result'
            and result['recovery'].get('attempt_id')==result['observation'].get('attempt_id')
            and result['observation'].get('metadata_sha256')==sha(encode(result.get('metadata'))))

def inspect(source,store,on_parser=None):
    if not store.new or (store.path/'intent.json').exists():
        return dict(observation=dict(state='HOLD',reason='existing attempt; receipt-only',operational_admission=False),recovery=recover(source,store))
    store.new=False
    identity=dict(attempt_id=str(uuid.uuid4()),composition_id=COMPOSITION_ID,contract_sha256=sha(encode(source.contract)))
    terminal=dict(**identity,state='HOLD',parser_started=False,relaunch_allowed=False,operational_admission=False)
    metadata=None
    phase='intent'
    try:
        store.write('intent.json',dict(**identity,state='unknown',input_contract=source.contract,relaunch_allowed=False))
        phase='input-authentication';blob,origin=authenticated(source)
        phase='verified-input-checkpoint'
        store.write('verified-input.json',dict(**identity,identity=origin,sha256=sha(blob),bytes=len(blob),sri=sri(blob)))
        phase='bounded-decompression'
        inflater=zlib.decompressobj(31);raw=inflater.decompress(blob,OUTER_CAP+1)
        if len(raw)>OUTER_CAP:raise ValueError('outer decompression ceiling')
        if not inflater.eof or inflater.unused_data or inflater.unconsumed_tail:raise ValueError('malformed/truncated/concatenated gzip boundary')
        terminal.update(outer_sha256=sha(raw),outer_bytes=len(raw))
        phase='outer-checkpoint'
        store.write('outer.json',dict(**identity,bytes=len(raw),sha256=sha(raw),cap=OUTER_CAP))
        phase='strict-parser';terminal['parser_started']=True
        if on_parser:on_parser(store)
        parsed=POLICY.parse_capped_raw(raw)
        metadata=dict(package_claims=parsed['package_claims'],declarations=parsed['declarations'],entries=parsed['entries'],inspection=parsed['inspection'],declaration_parse_limit=parsed['declaration_parse_limit'])
        if len(encode(metadata))>16384:
            metadata=None
            raise ValueError('diagnostic metadata ceiling')
        terminal['metadata_sha256']=sha(encode(metadata))
        terminal.update(state='diagnostic-pass',entries=len(parsed['entries']),declarations=len(parsed['declarations']),
                        exception_offsets=parsed['prefix_exception_offsets'],compatibility_qualified=False)
    except Exception as error:
        diagnostic=dict(code=getattr(error,'code',str(error))[:256],error_type=type(error).__name__,phase=phase,
                        field_id=getattr(error,'field',None),offending_absolute_byte_offset=getattr(error,'offset',None),
                        header_offset=getattr(error,'header',None),prefix_exception_offsets=getattr(error,'exception_offsets',[]))
        diagnostic.update(format_id=getattr(error,'format_id',None),format_bytes_hex=getattr(error,'format_bytes_hex',None),
                          field_offset=getattr(error,'field_offset',None),field_length=getattr(error,'field_length',None))
        terminal['diagnostic']=diagnostic
    terminal['phase']=phase
    try:
        terminal_hash=store.write('terminal.json',terminal)
        if store.failed:raise ValueError('earlier persistence failure')
        store.confirmed=dict(**identity,terminal_hash=terminal_hash)
        terminal['terminal_persisted']=True
    except Exception as error:
        terminal.update(terminal_persisted=False,persistence_error=type(error).__name__)
    return dict(observation=terminal,recovery=recover(source,store),metadata=metadata)
