import importlib.util
import json
from pathlib import Path
import stat
from types import SimpleNamespace
from unittest.mock import patch

B=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('caller_budget',B/'capture-stdio.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
actual=m.resource_guard(212992)
assert actual['newSinceEntry']>=actual['successor'] and actual['cumulative']>=37984513
review=(m.R/'pmg-v10-stdio-independent-review-2026-12-04.md').stat().st_size
target=37984513+2097152+1-review
sizes=[target//7]*6+[target-6*(target//7)]
def walk(root,followlinks=False):
    if Path(root)==m.R/'pmg-native-fixed-action-2026-12-04':return iter([(str(root),[],[f'file{i}' for i in range(7)])])
    return iter([])
def lstat(path):return SimpleNamespace(st_mode=stat.S_IFREG|0o600,st_size=sizes[int(path.name[-1])])
with patch.object(m.os,'walk',side_effect=walk),patch.object(Path,'lstat',lstat):
    try:m.resource_guard();assert False
    except RuntimeError:pass
with patch.object(m.os,'statvfs',return_value=SimpleNamespace(f_bavail=1,f_frsize=1)):
    try:m.resource_guard();assert False
    except RuntimeError:pass
print(json.dumps(dict(cases=[dict(name='actual full accounting guard includes selected old-directory additions through entry delta',passed=True),dict(name='fake cumulative new-output cap catches additions outside successor roots',passed=True),dict(name='fake below-floor capacity refuses',passed=True)],count=3,sourceScope='Final adapter resource seam; OS file/capacity observations mocked except first actual read-only guard; no process/control',actual=actual)))
