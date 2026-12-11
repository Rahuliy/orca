import base64, hashlib, hmac, json, re, zlib
COMPRESSED_CAP = 32768
OUTER_CAP = 65536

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



def parse_verified_raw(raw, blob, actual):
    # Exact legacy parse tail, after the wrapper durably verified and measured input.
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

