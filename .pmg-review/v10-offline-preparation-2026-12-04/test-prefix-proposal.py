import importlib.util
import json
from pathlib import Path

spec=importlib.util.spec_from_file_location('inactive_prefix',Path(__file__).with_name('prefix-exception-proposal.py'))
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
def fixture():
    value=bytearray(512);value[:8]=b'express\0';value[156]=ord('5');value[257:265]=b'ustar\x0000';value[476:500]=b'15113375750\0'*2
    return value
results=[]
def check(name,fn):fn();results.append(dict(name=name,passed=True))
def permitted():assert module.prefix_text(fixture(),0,module.OUTER_SHA256)==''
check('fake trusted digest plus exact exceptional header shape',permitted)
for name,change,offset,digest in [
    ('wrong outer digest',lambda h:None,0,'0'*64),
    ('later header',lambda h:None,512,module.OUTER_SHA256),
    ('GNU magic',lambda h:h.__setitem__(slice(257,265),b'ustar  \0'),0,module.OUTER_SHA256),
    ('wrong type',lambda h:h.__setitem__(156,ord('0')),0,module.OUTER_SHA256),
    ('arbitrary hidden payload',lambda h:h.__setitem__(476,ord('x')),0,module.OUTER_SHA256),
    ('earlier nonzero prefix tail',lambda h:h.__setitem__(400,ord('x')),0,module.OUTER_SHA256),
    ('other root',lambda h:h.__setitem__(slice(0,8),b'foreign\0'),0,module.OUTER_SHA256)]:
    def refuse(change=change,offset=offset,digest=digest):
        value=fixture();change(value)
        try:module.prefix_text(value,offset,digest);assert False
        except ValueError:pass
    check(name,refuse)
def standard():
    value=fixture();value[345:500]=b'\0'*155
    assert module.prefix_text(value,512,'other')==''
check('ordinary zero prefix compatibility',standard)
print(json.dumps(dict(scope='Synthetic header/digest arguments only; no archive read/decompression, caller integration, policy application or package admission',cases=results)))
