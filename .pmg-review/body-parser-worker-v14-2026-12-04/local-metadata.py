import base64,hashlib,json,os,sqlite3,stat,zlib,re
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action')
P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v14-2026-12-04')
DB=Path('/Users/rahuliyer/Library/pnpm/store/v11/index.db')
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
before=DB.stat();before_hash=sha(DB)
assert not any(Path(str(DB)+s).exists() for s in ('-wal','-shm','-journal'))
con=sqlite3.connect('file:'+str(DB)+'?mode=ro&immutable=1',uri=True)
try:
    schema=con.execute("SELECT name,sql FROM sqlite_schema WHERE name IN ('package_index','package_index_alias')").fetchall()
    rows=con.execute('SELECT key,length(data) FROM package_index WHERE key LIKE ? LIMIT 21',('%body-parser%',)).fetchall()
    aliases=con.execute('SELECT key,target FROM package_index_alias WHERE key LIKE ? OR target LIKE ? LIMIT 21',('%body-parser%','%body-parser%')).fetchall()
    node_shape=con.execute('SELECT key FROM package_index WHERE key LIKE ? LIMIT 2',('%@types/node@24.19.2',)).fetchall()
    assert len(rows)<21 and len(aliases)<21
finally:con.close()
after=DB.stat();assert before.st_mtime_ns==after.st_mtime_ns and before_hash==sha(DB)
assert not any(Path(str(DB)+s).exists() for s in ('-wal','-shm','-journal'))
typed=[key for key,_ in rows if '@types/body-parser@' in key or '@types%2fbody-parser@' in key or '@types+body-parser@' in key]
assert not typed
def manifests(package,version):
    root=Path('/Users/rahuliyer/Library/pnpm/store/v11/links/@')/package/version
    found=[]
    if root.is_dir():
        for variant in root.iterdir():
            path=variant/'node_modules'/package/'package.json'
            if path.is_file():
                data=path.read_bytes();assert len(data)<65536
                doc=json.loads(data);assert doc['name']==package and doc['version']==version
                found.append(dict(path=str(path),sha256=hashlib.sha256(data).hexdigest(),name=doc['name'],version=doc['version'],types=doc.get('types'),engines=doc.get('engines'),bodyParserRange=doc.get('dependencies',{}).get('body-parser')))
    return found
express=manifests('express','5.3.0');assert express
lock=W/'pnpm-lock.yaml';lock_text=lock.read_text();assert '@types/body-parser' not in lock_text
archive=W/'.pmg-review/express-diagnostic-read-corrected-2026-12-04/actual-inspection/verified-input.tgz'
fd=os.open(archive,os.O_RDONLY|os.O_NOFOLLOW)
try:
    info=os.fstat(fd);blob=os.read(fd,32769)
    assert stat.S_ISREG(info.st_mode) and (info.st_dev,info.st_ino,info.st_size)==(16777233,185640084,2645)
    assert hashlib.sha256(blob).hexdigest()=='c88bbca1dc366bb28fc6da3af746c14529c303f7eb13330705f92cb190c0e8bc'
    assert base64.b64encode(hashlib.sha512(blob).digest()).decode()=='sKYVuV7Sv9fbPIt/442koC7+IIwK5olP1KWeD88e/idgoJqDm3JV/YUiPwkoKK92ylff2MGxSz1CSjsXelx0YA=='
finally:os.close(fd)
inflate=zlib.decompressobj(31);raw=inflate.decompress(blob,65537)
assert len(raw)==12288 and inflate.eof and not inflate.unused_data and not inflate.unconsumed_tail
assert hashlib.sha256(raw).hexdigest()=='23f706b71d387f309effb90910568121f52506d1991b68df199a9fef4241374f'
mapping=json.loads((P.parent/'pmg-native-fixed-action-v12-2026-12-04/prefix-map.json').read_bytes())
entry=next(x for x in mapping['headers'] if x['member_name']=='express/index.d.ts')
base=entry['header_offset'];header=raw[base:base+512];assert hashlib.sha256(header).hexdigest()==entry['header_sha256']
text=raw[base+512:base+512+entry['size']].decode('utf8','strict')
api=[]
for number,line in enumerate(text.splitlines(),1):
    names=re.findall(r'\bbodyParser\.([A-Za-z_$][\w$]*)',line)
    if names:
        assert len(line.encode())<=512;api.append(dict(line=number,statement=line,members=names))
assert len(api)<=16
result=dict(cache=dict(path=str(DB),device=before.st_dev,inode=before.st_ino,bytes=before.st_size,sha256=before_hash,schema=schema,query='key LIKE %body-parser%; exact namespace filtering; alias key/target same bounded target',rows=rows,aliases=aliases,scopedKeyShape=node_shape,sidecars=False,readMode='SQLite cache catalog only, mode=ro immutable=1; no app DB/fixture',typedEntries=typed,limit='No catalogued selected declaration package; arbitrary orphan content-addressed blobs are not claimed absent or usable.'),
    linksDirectoryPresent=Path('/Users/rahuliyer/Library/pnpm/store/v11/links/@types/body-parser').exists(),expressRuntime=express,lock=dict(path=str(lock),sha256=sha(lock),bodyParserDeclarationReference=False),project=dict(path=str(W/'package.json'),sha256=sha(W/'package.json'),typescript='7.0.2 lock',nodeTypes='24.19.2 lock',nodeRuntime='24.14.1 retained pinned identity'),
    expressDeclaration=dict(source='authenticated retained @types/express 5.0.6',bytes=entry['size'],sha256=hashlib.sha256(text.encode()).hexdigest(),bodyParserAPI=api),
    localCandidate=None,reason='Runtime body-parser versions/SRIs are not declaration versions. No lock or catalogued exact @types/body-parser version/integrity is established.',conditionalRequestNeeded=True)
data=json.dumps(result,sort_keys=True,indent=2).encode();assert len(data)<32768
with (P/'local-metadata.json').open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
print(json.dumps(dict(bodyParserAPI=api,cacheTypedCandidates=0,expressRuntime=express,conditionalRequestNeeded=True)))
