import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('stdio_limits',Path(__file__).with_name('stdio-supervisor.py'))
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
calls=[]
with patch.object(module.resource,'setrlimit',side_effect=lambda kind,value:calls.append((kind,value))):
    module.child_limits()
assert calls==[(module.resource.RLIMIT_FSIZE,(2097152,2097152)),(module.resource.RLIMIT_CORE,(0,0))]
error=module.error_fields(OSError(1,'synthetic EPERM','/fixed/node'),'S99',['/fixed/node'])
assert error['errno']==1 and error['path']=='/fixed/node' and error['syscall'] is None and error['argv']==['/fixed/node']
print(json.dumps(dict(scope='fake resource.setrlimit and constructed OSError only; no process launch or host limit change',cases=[dict(name='retain v6 2MiB child file limit and zero core',passed=True),dict(name='preserve errno filename and exact argv without inventing syscall',passed=True)])))
