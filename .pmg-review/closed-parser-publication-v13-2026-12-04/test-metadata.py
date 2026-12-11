import gzip
import importlib.util
import io
import json
from pathlib import Path
import tarfile
from unittest.mock import patch
import os
import stat

B=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('loader',B/'loader.py')
loader=importlib.util.module_from_spec(spec);spec.loader.exec_module(loader);m=loader.load()
OUT=B/'metadata-synthetic';OUT.mkdir(mode=0o700,exist_ok=False)
CASES=[]
def check(name,fn):fn();CASES.append(dict(name=name,passed=True))
def archive(content=b'import core = require("express-serve-static-core");\n'):
    out=io.BytesIO()
    with tarfile.open(fileobj=out,mode='w:',format=tarfile.USTAR_FORMAT) as tar:
        for name,data in [('express/index.d.ts',content),('express/package.json',b'{"name":"@types/express","version":"5.0.6","types":"index.d.ts"}')]:
            member=tarfile.TarInfo(name);member.size=len(data);tar.addfile(member,io.BytesIO(data))
    return gzip.compress(out.getvalue(),mtime=0)
class Memory:
    def __init__(self,value):self.value=value;self.contract=dict(device='memory',inode='synthetic',bytes=len(value),sha256=m.sha(value),sri=m.sri(value));self.reads=0
    def read(self):self.reads+=1;return self.value,dict(device='memory',inode='synthetic',bytes=len(self.value))
def binding():
    result=m.inspect(Memory(archive()),m.Store(OUT/'binding'));assert m.success(result)
    assert result['metadata']['declarations'][0]['observed_import_reference_edges'][0]['modules']==['express-serve-static-core']
    result['metadata']['package_claims']['version']='different';assert not m.success(result)
check('metadata observations are hash-bound to confirmed diagnostic terminal',binding)
def cap():
    body=b''.join(('import x%d = require("module-%d");\n'%(i,i)).encode() for i in range(1000))
    result=m.inspect(Memory(archive(body)),m.Store(OUT/'cap'))
    assert not m.success(result) and result['metadata'] is None and result['observation']['diagnostic']['code']=='diagnostic metadata ceiling'
check('bounded outer cannot publish over-ceiling metadata',cap)
def parent_failure():
    path=OUT/'parent-failure';source=Memory(archive());actual=os.fsync
    def fsync(fd):
        if stat.S_ISDIR(os.fstat(fd).st_mode):raise OSError(5,'injected parser parent publication failure')
        return actual(fd)
    with patch.object(m.os,'fsync',side_effect=fsync):
        try:m.Store(path);assert False
        except OSError:pass
    result=m.inspect(source,m.Store(path),on_parser=lambda _:(_ for _ in ()).throw(AssertionError('relaunch')))
    assert source.reads==0 and result['recovery']['state']=='unknown'
check('failed parser directory publication stops before input or parser and reopening holds',parent_failure)
print(json.dumps(dict(cases=CASES,count=len(CASES),scope='Real parser/receipt and filesystem; generated archives remain in memory; injected parent fsync failure, no native executor or package admission.')))
