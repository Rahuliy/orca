"""Verified-snapshot parser wrapper; legacy acceptance is unchanged."""
if 'BOUND' not in globals() or 'legacy' not in globals(): raise ValueError('verified bootstrap required')
import base64, hashlib, hmac, json, os, pathlib, stat, uuid, zlib
P = BOUND.root
COMPRESSED_CAP = 32768
OUTER_CAP = 65536
RECEIPT_CAP = 4096
def format_id(header):
    magic = header[257:265]
    if magic == b'ustar\x0000': return 'posix-ustar'
    if magic == b'ustar  \x00': return 'gnu'
    if header[257:263] in (b'ustar\x00', b'ustar '): return 'legacy-admitted-unknown-version'
    return 'unsupported'

def field(header, base, ident, start, length, reason):
    return {'code': reason, 'format_id':format_id(header), 'field_id':ident,
            'header_offset':base, 'field_offset':base+start, 'field_length':length,
            'format_bytes_hex':header[257:265].hex(), 'acceptance_policy_changed':False}

def text_failure(header, base, ident, start, length):
    raw=header[start:start+length];parts=raw.split(b'\0',1)
    if len(parts)==2 and any(parts[1]):
        result=field(header,base,ident,start,length,'strict-padding-after-nul')
        nul=len(parts[0]);bad=next(i for i in range(nul+1,len(raw)) if raw[i])
        return {**result,'terminator_relative_offset':nul,'nonzero_tail_relative_offset':bad,
                'offending_absolute_byte_offset':base+start+bad}
    try: parts[0].decode('utf-8','strict')
    except UnicodeError: return field(header,base,ident,start,length,'field-utf8')
    return None

def _diagnose(raw, error):
    if isinstance(error,legacy.Refusal) and error.offset is not None:
        header=raw[error.header:error.header+512]
        return dict(code=error.code,field_id=error.field,offending_absolute_byte_offset=error.offset,header_offset=error.header,format_id=format_id(header),format_bytes_hex=header[257:265].hex(),field_offset=getattr(error,'field_offset',error.header+500 if error.field=='header.padding' else None),field_length=getattr(error,'field_length',12 if error.field=='header.padding' else None),acceptance_policy_changed=False)
    """Locate legacy's first failure without making an acceptance decision."""
    offset=0
    while offset+512<=len(raw):
        header=raw[offset:offset+512];base=offset;offset+=512
        if header==b'\0'*512:break
        try: expected=legacy.octal(header[148:156])
        except ValueError:return field(header,base,'tar.checksum',148,8,'numeric-field')
        if expected!=sum(header[:148])+8*32+sum(header[156:]):
            return field(header,base,'tar.checksum',148,8,'checksum')
        if header[257:263] not in (b'ustar\0',b'ustar '):
            return field(header,base,'tar.format',257,8,'unsupported-format')
        found=text_failure(header,base,'tar.name',0,100)
        if found:return found
        prefix_id={'gnu':'gnu-extension-in-legacy-prefix-view','posix-ustar':'ustar.name-prefix'}.get(format_id(header),'unknown-format.legacy-prefix-view')
        found=text_failure(header,base,prefix_id,345,155)
        if found:return found
        try:size=legacy.octal(header[124:136])
        except ValueError:return field(header,base,'tar.size',124,12,'numeric-field')
        if header[156:157] not in (b'0',b'\0',b'5'):
            return field(header,base,'tar.entry-type',156,1,'link-special-or-extended')
        found=text_failure(header,base,'tar.link-name',157,100)
        if found:return found
        if legacy.text(header[157:257]):return field(header,base,'tar.link-name',157,100,'nonempty-link-field')
        offset+=((size+511)//512)*512
    return {'code':'legacy-policy-refusal','format_id':'not-located','field_id':'not-located',
            'header_offset':None,'field_offset':None,'field_length':None,
            'legacy_error_type':type(error).__name__,'legacy_error':str(error)[:256],
            'acceptance_policy_changed':False}

def diagnose(raw,error):
    result=_diagnose(raw,error);offset=result.get('header_offset')
    result['member_name']=None;result['member_name_bytes_hex']=None;result['observed_name_before_nul']=None
    if isinstance(offset,int) and offset>=0 and offset+512<=len(raw):
        header=raw[offset:offset+512];result['member_name_bytes_hex']=header[:100].hex()
        try:result['observed_name_before_nul']=header[:100].split(b'\0',1)[0].decode('utf-8','strict')
        except UnicodeError:pass
        try:result['member_name']=legacy.text(header[:100])
        except (ValueError,UnicodeError):pass
    result['precise_location_available']=isinstance(result.get('offending_absolute_byte_offset'),int) or isinstance(result.get('field_offset'),int)
    return result

def budget(extra=0):
    return BOUND.guard(extra)

def inode(info):
    return (info.st_dev, info.st_ino)

def read_bounded(fd, cap):
    chunks=[];size=0
    while True:
        part=os.read(fd,min(4096,cap+1-size))
        if not part:break
        chunks.append(part);size+=len(part)
        if size>cap:raise ValueError('readback ceiling')
    return b''.join(chunks)

class Store:
    def __init__(self,path,failures=()):
        self.path=pathlib.Path(path);self.failures=set(failures);self.written=[];self.persistence_failed=False
        budget(1024);self.path.mkdir(mode=0o700,exist_ok=False)
        parent=os.open(self.path.parent,os.O_RDONLY|os.O_NOFOLLOW)
        try:os.fsync(parent)
        finally:os.close(parent)

    @classmethod
    def existing(cls,path):
        store=cls.__new__(cls);store.path=pathlib.Path(path);store.failures=set();store.written=[];store.persistence_failed=False
        return store

    def sync_directory(self):
        fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW)
        try:os.fsync(fd)
        finally:os.close(fd)

    def write(self,name,value):
        if name not in ('intent.json','verified-compressed.json','outer-length.json','terminal.json','metadata.json'):
            raise ValueError('unselected receipt name')
        payload=(json.dumps(value,sort_keys=True,indent=2)+'\n').encode()
        if len(payload)>(16384 if name=='metadata.json' else RECEIPT_CAP):raise ValueError('receipt ceiling')
        try:
            if name in self.failures:raise OSError('synthetic receipt write failure: '+name)
            budget(len(payload));fd=os.open(self.path/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,'wb') as stream:stream.write(payload);stream.flush();os.fsync(stream.fileno())
            if name+'-directory-fsync' in self.failures:raise OSError('synthetic receipt directory fsync failure: '+name)
            self.sync_directory()
            fd=os.open(self.path/name,os.O_RDONLY|os.O_NOFOLLOW)
            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode) or read_bounded(fd,len(payload)+1)!=payload:raise ValueError('receipt immediate readback')
                os.fsync(fd)
            finally:os.close(fd)
            self.written.append(name)
        except Exception:
            self.persistence_failed=True
            raise

    def read(self,name):
        fd=os.open(self.path/name,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):raise ValueError('receipt not regular')
            return json.loads(read_bounded(fd,16384 if name=='metadata.json' else RECEIPT_CAP))
        finally:os.close(fd)

    def retained_bytes(self,expected_identity,expected_length,expected_hash):
        final=self.path/'verified-input.tgz'
        fd=os.open(final,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            info=os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or inode(info)!=tuple(expected_identity) or info.st_size!=expected_length:
                raise ValueError('final artifact identity/length mismatch')
            saved=read_bounded(fd,COMPRESSED_CAP)
            after=os.fstat(fd);current=final.lstat()
            if (not stat.S_ISREG(current.st_mode) or inode(current)!=tuple(expected_identity) or inode(after)!=tuple(expected_identity)
                or current.st_size!=expected_length or after.st_size!=expected_length):
                raise ValueError('final artifact changed')
            if len(saved)!=expected_length or hashlib.sha256(saved).hexdigest()!=expected_hash:
                raise ValueError('final artifact full readback mismatch')
            os.fsync(fd)
            return saved
        finally:os.close(fd)

    def retain_verified(self,blob,input_hash,expected_sri):
        if len(blob)>COMPRESSED_CAP or hashlib.sha256(blob).hexdigest()!=input_hash:raise ValueError('retention input mismatch')
        actual='sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode()
        if not hmac.compare_digest(actual,expected_sri):raise ValueError('retention SRI mismatch')
        if 'artifact-before-write' in self.failures:raise OSError('synthetic artifact failure before write')
        temp=self.path/'.verified-input.partial';final=self.path/'verified-input.tgz'
        budget(len(blob));fd=os.open(temp,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        identity=os.fstat(fd)
        try:
            done=0
            while done<len(blob):
                count=os.write(fd,blob[done:])
                if not count:raise OSError('short artifact write')
                done+=count
            if 'artifact-after-write' in self.failures:raise OSError('synthetic artifact failure after write')
            os.fsync(fd);os.lseek(fd,0,os.SEEK_SET)
            saved=read_bounded(fd,COMPRESSED_CAP)
            if len(saved)!=len(blob) or hashlib.sha256(saved).hexdigest()!=input_hash:raise ValueError('partial artifact readback mismatch')
            current=temp.lstat()
            if not stat.S_ISREG(current.st_mode) or inode(current)!=inode(identity):raise ValueError('owned partial replaced')
            # link creates the final name exclusively; it never replaces an existing target.
            budget(len(blob));os.link(temp,final,follow_symlinks=False)
            self.retained_bytes(inode(identity),len(blob),input_hash)
            self.sync_directory()
            self.written.append('verified-input.tgz')
            return {'dev':identity.st_dev,'ino':identity.st_ino,'bytes':len(blob)}
        except Exception:
            self.persistence_failed=True
            raise
        finally:
            try:
                try:current=temp.lstat()
                except FileNotFoundError:current=None
                if current is not None and stat.S_ISREG(current.st_mode) and inode(current)==inode(identity):
                    temp.unlink();self.sync_directory()
            except Exception:
                self.persistence_failed=True
                raise
            finally:os.close(fd)

def recover(store):
    unknown={'state':'unknown','relaunch_allowed':False}
    try:
        if store.persistence_failed:return unknown
        intent=store.read('intent.json');terminal=store.read('terminal.json')
        if terminal.get('attempt_id')!=intent['attempt_id'] or terminal.get('input_sha256')!=intent['input_sha256']:return unknown
        if terminal.get('state')=='accepted-by-unchanged-policy' and terminal.get('parser_started') is not True:return unknown
        if terminal.get('parser_started'):
            compressed=store.read('verified-compressed.json');outer=store.read('outer-length.json')
            for row in (compressed,outer):
                if row.get('attempt_id')!=intent['attempt_id'] or row.get('input_sha256')!=intent['input_sha256']:return unknown
            owned=terminal['artifact_identity']
            saved=store.retained_bytes((owned['dev'],owned['ino']),compressed['measured_compressed_bytes'],intent['input_sha256'])
            actual='sha512-'+base64.b64encode(hashlib.sha512(saved).digest()).decode()
            if not compressed.get('sri_matched') or actual!=intent['expected_sri'] or actual!=compressed['measured_sri']:return unknown
        if terminal.get('state')=='accepted-by-unchanged-policy':
            metadata=store.read('metadata.json')
            if metadata.get('attempt_id')!=intent['attempt_id'] or metadata.get('input_sha256')!=intent['input_sha256']:return unknown
            payload=json.dumps(metadata,sort_keys=True,separators=(',',':')).encode()
            if hashlib.sha256(payload).hexdigest()!=terminal.get('metadata_sha256'):return unknown
        return {'state':'recorded-parser-result' if terminal.get('state')=='accepted-by-unchanged-policy' else 'recorded-hold',
                'relaunch_allowed':False,'attempt_id':intent['attempt_id'],'input_sha256':intent['input_sha256']}
    except (OSError,ValueError,KeyError,TypeError):return unknown

def inspection_success(result):
    try:
        observed=result['test_driver_observation'];recorded=result['durable_recovery']
        return (observed['state']=='accepted-by-unchanged-policy' and observed['terminal_persisted'] is True
                and observed['parser_started'] is True and observed['outer_length_observation']['admitted'] is True
                and recorded['state']=='recorded-parser-result' and recorded['relaunch_allowed'] is False
                and bool(observed['attempt_id']) and bool(observed['input_sha256'])
                and recorded['attempt_id']==observed['attempt_id'] and recorded['input_sha256']==observed['input_sha256'])
    except (KeyError,TypeError):return False

def inspect_offline(blob,expected_sri,store,on_parser=None,acquisition_attempt_id=None):
    attempt=str(uuid.uuid4());input_hash=hashlib.sha256(blob).hexdigest();phase='intent';parser_started=False
    identity={'attempt_id':attempt,'input_sha256':input_hash}
    terminal={**identity,'state':'HOLD','parser_started':False,'relaunch_allowed':False}
    try:
        store.write('intent.json',{**identity,'state':'unknown until terminal','relaunch_allowed':False,
                    'network_enabled':False,'acquisition_attempt_id':acquisition_attempt_id,'expected_sri':expected_sri,
                    'new_read_selected':acquisition_attempt_id is not None})
        phase='compressed-verification';terminal['observed_compressed_bytes']=len(blob)
        if len(blob)>COMPRESSED_CAP:raise ValueError('compressed ceiling')
        actual='sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode()
        if not hmac.compare_digest(actual,expected_sri):raise ValueError('SRI mismatch before parsing')
        phase='compressed-checkpoint'
        store.write('verified-compressed.json',{**identity,'measured_compressed_bytes':len(blob),
                    'measured_sha256':input_hash,'measured_sri':actual,'compressed_cap':COMPRESSED_CAP,'sri_matched':True})
        phase='verified-retention';terminal['artifact_identity']=store.retain_verified(blob,input_hash,actual)
        phase='bounded-decompression';inflate=zlib.decompressobj(31);raw=inflate.decompress(blob,OUTER_CAP+1)
        terminal['outer_length_observation']={'produced_bytes':len(raw),'complete':inflate.eof,'admitted':False,'cap':OUTER_CAP}
        if len(raw)>OUTER_CAP:raise ValueError('outer decompression ceiling')
        if not inflate.eof or inflate.unconsumed_tail or inflate.unused_data:raise ValueError('malformed gzip boundary')
        phase='outer-checkpoint'
        store.write('outer-length.json',{**identity,'measured_outer_bytes':len(raw),'outer_cap':OUTER_CAP,'outer_sha256':hashlib.sha256(raw).hexdigest()})
        terminal['outer_length_observation']['admitted']=True;phase='legacy-parser';parser_started=True
        if on_parser:on_parser(store)
        try:
            result=legacy.parse_verified_raw(raw,blob,actual)
            metadata={**identity,'package_claims':result['package_claims'],'entries':result['entries'],'declarations':result['declarations'],'compatibility_qualified':False,'operational_admission':False}
            encoded=json.dumps(metadata,sort_keys=True,separators=(',',':')).encode()
            if len(encoded)>12288:raise ValueError('bounded metadata projection ceiling')
            store.write('metadata.json',metadata)
            terminal['metadata_sha256']=hashlib.sha256(encoded).hexdigest()
            terminal.update(state='accepted-by-unchanged-policy',entry_count=len(result['entries']),declarations=len(result['declarations']),compatibility_qualified=False)
        except Exception as error:terminal['diagnostic']=diagnose(raw,error)
    except Exception as error:terminal['diagnostic']={'code':'checkpoint-or-boundary-hold','phase':phase,'error_type':type(error).__name__,'error':str(error)[:256]}
    terminal.update(phase=phase,parser_started=parser_started)
    try:store.write('terminal.json',terminal);terminal['terminal_persisted']=True
    except Exception as error:terminal.update(terminal_persisted=False,persistence_error=type(error).__name__)
    return {'test_driver_observation':terminal,'durable_recovery':recover(store)}

