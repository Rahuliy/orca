import gzip,hashlib,importlib.util,io,json,os,tarfile
from pathlib import Path
B=Path(__file__).resolve().parent
P=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v16-2026-12-04')
spec=importlib.util.spec_from_file_location('loader',B/'retained-loader.py');loader=importlib.util.module_from_spec(spec);spec.loader.exec_module(loader);m=loader.load()
OUT=P/'synthetic-budget-binding';OUT.mkdir(mode=0o700);CASES=[]
def check(name,fn):fn();CASES.append(dict(name=name,passed=True))
def input_blob():
    output=io.BytesIO()
    with tarfile.open(fileobj=output,mode='w',format=tarfile.USTAR_FORMAT) as archive:
        for name,data in [('body-parser/index.d.ts',b'declare function json(): void;'),('body-parser/package.json',b'{"name":"@types/body-parser","version":"2.2.0","types":"index.d.ts"}')]:
            header=tarfile.TarInfo(name);header.size=len(data);archive.addfile(header,io.BytesIO(data))
    return gzip.compress(output.getvalue(),mtime=0)
class Source:
    def __init__(self):
        self.blob=input_blob();self.contract=dict(device='synthetic',inode='source-free',bytes=len(self.blob),sha256=m.sha(self.blob),sri=m.sri(self.blob))
    def read(self):return self.blob,dict(device='synthetic',inode='source-free',bytes=len(self.blob))
def complete():
    source=Source();store=m.Store(OUT/'valid');result=m.inspect(source,store)
    assert m.success(result) and result['observation']['composition_id']==m.COMPOSITION_ID
    assert store.read('metadata.json')[0]['composition_id']==m.COMPOSITION_ID
    assert m.inspect(source,store)['recovery']['state']=='recorded-parser-result'
check('whole parser/current helper identity/real receipts remain bound after stricter resource accounting',complete)
for stage in ['open','write','fsync','directory-fsync','readback']:
    def refusal(stage=stage):
        result=m.inspect(Source(),m.Store(OUT/('metadata-'+stage),failures=['metadata.json:'+stage]))
        assert not m.success(result) and result['recovery']['state']=='unknown'
    check('metadata '+stage+' fault under final resource binding',refusal)
def counts():
    directory=OUT/'counting';directory.mkdir(mode=0o700);regular=directory/'regular';regular.write_bytes(b'source-free')
    os.link(regular,directory/'hardlink');(directory/'symlink').symlink_to('regular')
    expected=sum(path.lstat().st_size for path in directory.iterdir())
    assert sum(m.BUDGET.sizes([directory]))==expected==2*len(b'source-free')+len('regular')
check('every regular/hardlink pathname and symlink payload is counted without following',counts)
def old_guard_block():
    path=B.parent/'body-parser-archive-v15-2026-12-04/stage-budget.py';assert hashlib.sha256(path.read_bytes()).hexdigest()=='95aa51bfd249cf39f9b26729546b2c9b2a348532918c4a4d8156355e29cfb9eb'
    spec=importlib.util.spec_from_file_location('immutable_old_guard',path);old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    try:old.guard(212992);raise AssertionError('old Worker unexpectedly launchable')
    except RuntimeError:pass
check('immutable Worker guard still refuses its actual prelaunch reservation; no invocation',old_guard_block)
print(json.dumps(dict(count=len(CASES),cases=CASES,compositionId=m.COMPOSITION_ID,scope='Final resource guard and whole real parser/receipt code on generated synthetic bytes; real owned filesystem metadata fault cases, hardlinks and symlink payload accounting; pure read-only old guard evaluation, no retained interpretation or native control.')))
