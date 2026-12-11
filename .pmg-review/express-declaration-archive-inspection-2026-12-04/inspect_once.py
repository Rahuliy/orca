"""One pinned archive read; bounded in-memory gzip/TAR/declaration inspection."""
import base64, datetime, hashlib, hmac, json, os, pathlib, re, signal, ssl, time, zlib
import urllib.error, urllib.request

P = pathlib.Path(__file__).resolve().parent
W = P.parents[1]
B = pathlib.Path('/Users/rahuliyer/.orca/bots/gordon/reviews')
PROPOSAL_SHA = '5a091634189ff7ff1b4154331afa87b67b105b8f7c6902dd710a18d57b0b39aa'
COMPRESSED_CAP = 32768
OUTER_CAP = 65536
FLOOR = 5375135956
TOTAL_CAP = 67108864
OWN_CAP = 131072

def octal(field):
    field = field.strip(b'\0 ')
    if not field: return 0
    if any(x not in b'01234567' for x in field): raise ValueError('non-octal TAR boundary')
    return int(field, 8)

def text(field):
    parts = field.split(b'\0', 1)
    if len(parts) == 2 and any(parts[1]): raise ValueError('TAR field junk after NUL')
    return parts[0].decode('utf-8', 'strict')

def verify_and_inspect(blob, expected_sri):
    if len(blob) > COMPRESSED_CAP: raise ValueError('compressed ceiling')
    actual = 'sha512-' + base64.b64encode(hashlib.sha512(blob).digest()).decode()
    if not hmac.compare_digest(actual, expected_sri): raise ValueError('SRI mismatch before parsing')
    inflate = zlib.decompressobj(31)
    raw = inflate.decompress(blob, OUTER_CAP + 1)
    if len(raw) > OUTER_CAP: raise ValueError('outer decompression ceiling')
    if not inflate.eof or inflate.unconsumed_tail or inflate.unused_data:
        raise ValueError('malformed/truncated/concatenated gzip boundary')
    if len(raw) % 512: raise ValueError('unaligned outer TAR')
    offset = 0; names = set(); records = []; declarations = []; package = None; ended = False
    while offset + 512 <= len(raw):
        header = raw[offset:offset+512]; offset += 512
        if header == b'\0' * 512:
            if raw[offset:offset+512] != b'\0' * 512 or any(raw[offset:]):
                raise ValueError('malformed TAR end boundary')
            ended = True; break
        if len(records) >= 16: raise ValueError('entry count ceiling')
        if octal(header[148:156]) != sum(header[:148]) + 8 * 32 + sum(header[156:]):
            raise ValueError('TAR checksum mismatch')
        if header[257:263] not in (b'ustar\0', b'ustar '): raise ValueError('unsupported TAR format')
        name = text(header[:100]); prefix = text(header[345:500])
        if prefix: name = prefix + '/' + name
        kind = header[156:157]; size = octal(header[124:136])
        if kind not in (b'0', b'\0', b'5') or text(header[157:257]):
            raise ValueError('link/special/extended entry refused')
        canonical = name[:-1] if kind == b'5' and name.endswith('/') else name
        parts = canonical.split('/')
        if not canonical or len(name.encode()) > 1024 or '\\' in name or ':' in name or any(ord(c) < 32 for c in name) or any(x in ('', '.', '..') for x in parts) or parts[0] not in ('express','package'):
            raise ValueError('path escape or unexpected package root')
        if canonical in names: raise ValueError('duplicate TAR entry')
        names.add(canonical)
        padded = ((size + 511) // 512) * 512
        if size > OUTER_CAP or offset + padded > len(raw): raise ValueError('truncated TAR entry')
        content = raw[offset:offset+size]
        if any(raw[offset+size:offset+padded]): raise ValueError('nonzero entry padding')
        offset += padded
        if kind == b'5' and size: raise ValueError('nonempty directory entry')
        record = {'name':name,'type':'directory' if kind == b'5' else 'file','bytes':size,
                  'sha256':hashlib.sha256(content).hexdigest()}
        records.append(record)
        if kind == b'5': continue
        relative = '/'.join(parts[1:])
        if not relative: raise ValueError('file at package root')
        if not (relative.endswith('.d.ts') or relative in ('package.json','LICENSE','README.md')):
            raise ValueError('unexpected ordinary entry: ' + relative)
        if relative == 'package.json':
            if package is not None: raise ValueError('duplicate package manifest')
            package = json.loads(content)
        if relative.endswith('.d.ts'):
            lines = content.decode('utf-8','strict').splitlines(); edges=[]
            for number, line in enumerate(lines, 1):
                modules=re.findall(r'''(?:\bfrom\s+|\bimport\s*\(\s*|\brequire\s*\(\s*|^\s*import\s*)["']([^"']+)["']''',line)
                references=re.findall(r'''<reference\s+(?:types|path)=["']([^"']+)["']''',line)
                if modules or references:
                    if len(line.encode()) > 2048: raise ValueError('declaration statement ceiling')
                    edges.append({'line':number,'statement':line,'modules':modules,'references':references})
            declarations.append({'name':name,'bytes':size,'sha256':record['sha256'],'observed_import_reference_edges':edges})
    if not ended: raise ValueError('missing TAR end')
    if not isinstance(package,dict) or package.get('name')!='@types/express' or package.get('version')!='5.0.6':
        raise ValueError('manifest provenance mismatch')
    if not declarations or package.get('types') != 'index.d.ts': raise ValueError('missing expected declarations')
    return {'compressed_bytes':len(blob),'compressed_sha256':hashlib.sha256(blob).hexdigest(),
            'verified_sri':actual,'outer_tar_bytes':len(raw),'entries':records,'declarations':declarations,
            'package_claims':{k:package.get(k) for k in ('name','version','types','typings','exports','dependencies','peerDependencies','typeScriptVersion','typesVersions')},
            'inspection':'in memory only; no extraction, imports or evaluation',
            'declaration_parse_limit':'Simple literal import/reference observations; no TypeScript compatibility or full AST/semantic claim.'}

def budget(extra):
    roots=[B/'pmg-native-fixed-action-2026-12-04',B/'pmg-native-fixed-action-correction-2026-12-04']+sorted(B.glob('pmg-native-fixed-action-v[0-9]*-2026-12-04'))+[W/'.pmg-review']
    sizes=[x.stat().st_size for root in roots for x in root.rglob('*') if x.is_file() and not x.is_symlink()]
    own=sum(x.stat().st_size for x in P.iterdir() if x.is_file()); st=os.statvfs(P)
    row={'free':st.f_bavail*st.f_frsize,'used':sum(sizes),'largest':max(sizes,default=0),'own':own,'extra':extra}
    if row['free']<FLOOR or row['used']+extra>TOTAL_CAP or row['largest']>8388608 or own+extra>OWN_CAP:
        raise RuntimeError('evidence budget refused: '+json.dumps(row,sort_keys=True))
    return row

def save(name,value):
    payload=value if isinstance(value,bytes) else (json.dumps(value,indent=2)+'\n').encode()
    budget(len(payload));fd=os.open(P/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as f:f.write(payload);f.flush();os.fsync(f.fileno())
    fd=os.open(P,os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):raise ValueError('redirect refused: '+str(code))

def deadline(sig,frame):raise TimeoutError('15-second total network deadline')

def main():
    selection=P/'selection.json';assert hashlib.sha256(selection.read_bytes()).hexdigest()==PROPOSAL_SHA
    selected=json.loads(selection.read_text());url=selected['url'];started=time.monotonic()
    receipt={'url':url,'method':'GET','attempts':1,'redirects':False,'retries':False,'credentials':False,'proxy':False,
             'compressed_cap':COMPRESSED_CAP,'outer_cap':OUTER_CAP,'network_deadline_seconds':15,'parent_deadline_seconds':20,
             'pid':os.getpid(),'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
             'controller_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
             'selection_sha256':PROPOSAL_SHA,'initial_budget':budget(8192)}
    save('attempt.json',{**receipt,'state':'intent; unknown until receipt; no retry'})
    try:
        ca=pathlib.Path('/private/etc/ssl/cert.pem');context=ssl.create_default_context(cafile=str(ca))
        assert context.check_hostname and context.verify_mode==ssl.CERT_REQUIRED
        receipt['ca_sha256']=hashlib.sha256(ca.read_bytes()).hexdigest()
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=context))
        req=urllib.request.Request(url,headers={'Accept':'application/octet-stream','Accept-Encoding':'identity','User-Agent':'Gordon-PMG-one-archive-inspection'},method='GET')
        signal.signal(signal.SIGALRM,deadline);signal.setitimer(signal.ITIMER_REAL,15)
        with opener.open(req,timeout=10) as response:
            receipt.update(status=response.status,final_url=response.url)
            if response.status!=200 or response.url!=url:raise ValueError('unexpected HTTP status/URL')
            if response.headers.get('Content-Encoding','identity').lower()!='identity':raise ValueError('unexpected content encoding')
            length=response.headers.get('Content-Length')
            if length is not None and (not length.isdecimal() or int(length)>COMPRESSED_CAP):raise ValueError('declared compressed ceiling')
            blob=response.read(COMPRESSED_CAP+1);receipt['observed_compressed_bytes']=len(blob)
            if len(blob)>COMPRESSED_CAP:raise ValueError('compressed ceiling')
            if length is not None and len(blob)!=int(length):raise ValueError('truncated response')
        signal.setitimer(signal.ITIMER_REAL,0)
        inspected=verify_and_inspect(blob,selected['integrity'])
        prior=json.loads((W/'.pmg-review/express-publisher-metadata-2026-12-04/response.json').read_bytes())
        for key in ('dependencies','types','typeScriptVersion'):
            if inspected['package_claims'].get(key)!=prior.get(key):raise ValueError('publisher/archive claim mismatch: '+key)
        save('archive.tgz',blob);save('inspection.json',inspected)
        receipt.update(state='verified-archive-inspection-only',compressed_sha256=inspected['compressed_sha256'],verified_sri=inspected['verified_sri'],outer_tar_bytes=inspected['outer_tar_bytes'],entry_count=len(inspected['entries']),compatibility_qualified=False,dependency_closure_qualified=False)
    except Exception as error:
        receipt.update(state='HOLD',error_type=type(error).__name__,error=str(error)[:1024])
        if isinstance(error,urllib.error.HTTPError):receipt['status']=error.code
    finally:
        signal.setitimer(signal.ITIMER_REAL,0);receipt['elapsed_seconds']=round(time.monotonic()-started,4)
        receipt['final_budget']=budget(8192);save('receipt.json',receipt)
    print(json.dumps(receipt,indent=2))
    return 0 if receipt['state']=='verified-archive-inspection-only' else 1

if __name__=='__main__':raise SystemExit(main())
