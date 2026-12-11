import importlib.util
import json
import os
from pathlib import Path

B=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('bound_loader',B/'loader.py')
loader=importlib.util.module_from_spec(spec);spec.loader.exec_module(loader)
m=loader.load();before=m.budget(32768)
input_path=B.parent/'express-diagnostic-read-corrected-2026-12-04/actual-inspection/verified-input.tgz'
source=m.FileInput(input_path,dict(device=16777233,inode=185640084,bytes=2645,
    sha256='c88bbca1dc366bb28fc6da3af746c14529c303f7eb13330705f92cb190c0e8bc',
    sri='sha512-sKYVuV7Sv9fbPIt/442koC7+IIwK5olP1KWeD88e/idgoJqDm3JV/YUiPwkoKK92ylff2MGxSz1CSjsXelx0YA=='))
store=m.Store(B/'actual-diagnostic')
result=m.inspect(source,store)
output=dict(result=result,before=before,after=m.budget(),diagnostic_only=True,
    operational_admission=False,original_strict_HOLD_preserved=True,new_acquisition=False)
payload=json.dumps(output,sort_keys=True,indent=2).encode();assert len(payload)<=16384
path=Path('/Users/rahuliyer/.orca/bots/gordon/reviews/pmg-native-fixed-action-v13-2026-12-04/actual-result.json')
with path.open('xb') as file:file.write(payload);file.flush();os.fsync(file.fileno())
directory=os.open(path.parent,os.O_RDONLY)
try:os.fsync(directory)
finally:os.close(directory)
print(json.dumps(output))
raise SystemExit(0 if m.success(result) else 1)
