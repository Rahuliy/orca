"""Inactive offline wrapper: legacy acceptance unchanged; durable bounded diagnostics."""
import base64, hashlib, hmac, importlib.util, json, os, pathlib, uuid, zlib

P = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('express_legacy_offline_policy', P/'legacy_policy.py')
legacy = importlib.util.module_from_spec(spec); spec.loader.exec_module(legacy)
COMPRESSED_CAP = 32768
OUTER_CAP = 65536
NETWORK_ENABLED = False
NEW_READ_SELECTED = False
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

def diagnose(raw, error):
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

def budget(extra=0):
    W=P.parents[1];B=pathlib.Path('/Users/rahuliyer/.orca/bots/gordon/reviews')
    roots=[B/'pmg-native-fixed-action-2026-12-04',B/'pmg-native-fixed-action-correction-2026-12-04']+sorted(B.glob('pmg-native-fixed-action-v[0-9]*-2026-12-04'))+[W/'.pmg-review']
    sizes=[x.stat().st_size for r in roots for x in r.rglob('*') if x.is_file() and not x.is_symlink()]
    own=sum(x.stat().st_size for x in P.rglob('*') if x.is_file() and not x.is_symlink())
    st=os.statvfs(P);free=st.f_bavail*st.f_frsize
    if free<5375135956 or sum(sizes)+extra>67108864 or max(sizes,default=0)>8388608 or own+extra>262144:
        raise RuntimeError('protected receipt budget unavailable')
    return {'free':free,'cumulative':sum(sizes),'own':own,'prospective':extra}

class Store:
    def __init__(self, path, failures=()):
        self.path=pathlib.Path(path);self.failures=set(failures);self.written=[]
        budget(1024);self.path.mkdir(mode=0o700,exist_ok=False)
        directory=os.open(self.path.parent,os.O_RDONLY)
        try:os.fsync(directory)
        finally:os.close(directory)
    def write(self,name,value):
        if name not in ('intent.json','verified-compressed.json','outer-length.json','terminal.json'):
            raise ValueError('unselected receipt name')
        payload=(json.dumps(value,sort_keys=True,indent=2)+'\n').encode()
        if len(payload)>RECEIPT_CAP:raise ValueError('receipt ceiling')
        if name in self.failures:raise OSError('synthetic receipt persistence failure: '+name)
        budget(len(payload))
        fd=os.open(self.path/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'wb') as stream:
            stream.write(payload);stream.flush();os.fsync(stream.fileno())
        fd=os.open(self.path,os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
        self.written.append(name)
    def read(self,name):return json.loads((self.path/name).read_text())
    def retain_verified(self,blob,input_hash,expected_sri):
        if len(blob)>COMPRESSED_CAP or hashlib.sha256(blob).hexdigest()!=input_hash:
            raise ValueError('retention input mismatch')
        actual='sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode()
        if not hmac.compare_digest(actual,expected_sri):raise ValueError('retention SRI mismatch')
        if 'artifact-before-write' in self.failures:raise OSError('synthetic artifact failure before write')
        temp=self.path/'.verified-input.partial';final=self.path/'verified-input.tgz'
        if final.exists() or final.is_symlink():raise FileExistsError('retained artifact already exists')
        budget(len(blob));fd=os.open(temp,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        identity=os.fstat(fd);committed=False
        try:
            with os.fdopen(fd,'w+b',buffering=0) as stream:
                done=0
                while done<len(blob):
                    count=stream.write(blob[done:])
                    if not count:raise OSError('short retained-artifact write')
                    done+=count
                if 'artifact-after-write' in self.failures:raise OSError('synthetic artifact failure after write')
                stream.flush();os.fsync(stream.fileno());stream.seek(0)
                saved=stream.read(COMPRESSED_CAP+1)
                if len(saved)!=len(blob) or hashlib.sha256(saved).hexdigest()!=input_hash:
                    raise ValueError('retained artifact readback mismatch')
            if final.exists() or final.is_symlink():raise FileExistsError('retained artifact target changed')
            os.rename(temp,final);committed=True
            directory=os.open(self.path,os.O_RDONLY)
            try:os.fsync(directory)
            finally:os.close(directory)
            self.written.append('verified-input.tgz')
        finally:
            if not committed and temp.exists():
                current=temp.lstat()
                if (current.st_dev,current.st_ino)==(identity.st_dev,identity.st_ino):
                    temp.unlink();directory=os.open(self.path,os.O_RDONLY)
                    try:os.fsync(directory)
                    finally:os.close(directory)

def recover(store):
    unknown={'state':'unknown','relaunch_allowed':False}
    try:
        intent=store.read('intent.json');terminal=store.read('terminal.json')
        if terminal.get('attempt_id')!=intent['attempt_id'] or terminal.get('input_sha256')!=intent['input_sha256']:
            return unknown
        if terminal.get('parser_started'):
            compressed=store.read('verified-compressed.json');outer=store.read('outer-length.json')
            for row in (compressed,outer):
                if row.get('attempt_id')!=intent['attempt_id'] or row.get('input_sha256')!=intent['input_sha256']:return unknown
            artifact=store.path/'verified-input.tgz'
            if artifact.is_symlink() or not artifact.is_file() or artifact.stat().st_size>COMPRESSED_CAP:
                return unknown
            if hashlib.sha256(artifact.read_bytes()).hexdigest()!=intent['input_sha256']:return unknown
        return {'state':'recorded-parser-result' if terminal.get('state')=='accepted-by-unchanged-policy' else 'recorded-hold',
                'relaunch_allowed':False,'attempt_id':intent['attempt_id']}
    except (OSError,ValueError,KeyError,TypeError):return unknown

def inspect_offline(blob, expected_sri, store, on_parser=None, acquisition_attempt_id=None):
    attempt=str(uuid.uuid4());input_hash=hashlib.sha256(blob).hexdigest();phase='intent';parser_started=False
    identity={'attempt_id':attempt,'input_sha256':input_hash}
    terminal={**identity,'state':'HOLD','parser_started':False,'relaunch_allowed':False}
    try:
        store.write('intent.json',{**identity,'state':'unknown until terminal','relaunch_allowed':False,
                                 'network_enabled':False,'acquisition_attempt_id':acquisition_attempt_id,
                                 'new_read_selected':acquisition_attempt_id is not None})
        phase='compressed-verification'
        terminal['observed_compressed_bytes']=len(blob)
        if len(blob)>COMPRESSED_CAP:raise ValueError('compressed ceiling')
        actual='sha512-'+base64.b64encode(hashlib.sha512(blob).digest()).decode()
        if not hmac.compare_digest(actual,expected_sri):raise ValueError('SRI mismatch before parsing')
        phase='compressed-checkpoint'
        store.write('verified-compressed.json',{**identity,'measured_compressed_bytes':len(blob),
                    'measured_sha256':input_hash,'measured_sri':actual,'compressed_cap':COMPRESSED_CAP,'sri_matched':True})
        phase='verified-retention'
        store.retain_verified(blob,input_hash,actual)
        phase='bounded-decompression'
        inflate=zlib.decompressobj(31);raw=inflate.decompress(blob,OUTER_CAP+1)
        terminal['outer_length_observation']={'produced_bytes':len(raw),'complete':inflate.eof,
                                              'admitted':False,'cap':OUTER_CAP}
        if len(raw)>OUTER_CAP:raise ValueError('outer decompression ceiling')
        if not inflate.eof or inflate.unconsumed_tail or inflate.unused_data:raise ValueError('malformed gzip boundary')
        phase='outer-checkpoint'
        store.write('outer-length.json',{**identity,'measured_outer_bytes':len(raw),'outer_cap':OUTER_CAP,
                                        'outer_sha256':hashlib.sha256(raw).hexdigest()})
        terminal['outer_length_observation']['admitted']=True
        phase='legacy-parser';parser_started=True
        if on_parser:on_parser(store)
        try:
            result=legacy.parse_verified_raw(raw,blob,actual)
            terminal.update(state='accepted-by-unchanged-policy',entry_count=len(result['entries']),
                            declarations=len(result['declarations']),compatibility_qualified=False)
        except Exception as error:
            terminal['diagnostic']=diagnose(raw,error)
    except Exception as error:
        terminal['diagnostic']={'code':'checkpoint-or-boundary-hold','phase':phase,
                                'error_type':type(error).__name__,'error':str(error)[:256]}
    terminal.update(phase=phase,parser_started=parser_started)
    try:store.write('terminal.json',terminal);terminal['terminal_persisted']=True
    except Exception as error:terminal.update(terminal_persisted=False,persistence_error=type(error).__name__)
    return {'test_driver_observation':terminal,'durable_recovery':recover(store)}
