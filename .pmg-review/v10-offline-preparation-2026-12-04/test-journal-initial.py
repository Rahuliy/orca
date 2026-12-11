import errno
import importlib.util
import json
import os
from pathlib import Path
import stat
from unittest.mock import patch

BASE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('initial_journal',BASE/'stdio-supervisor.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
results=[]
for label,directory_only in [('initial-file-fsync',False),('initial-directory-fsync',True)]:
    path=BASE/'synthetic-state'/f'{label}.bin'
    actual=os.fsync
    def fail(fd):
        if not directory_only or stat.S_ISDIR(os.fstat(fd).st_mode): raise OSError(errno.ENOSPC,'synthetic persistence fault')
        return actual(fd)
    with patch.object(module.os,'fsync',side_effect=fail):
        try:module.Journal(path,dict(attempt=label));assert False
        except OSError as error:assert error.errno==errno.ENOSPC
    assert path.stat().st_size==32768
    try:module.Journal(path,dict(attempt='forbidden-relaunch'));assert False
    except FileExistsError:pass
    results.append(dict(name=label,passed=True,disposition='unknown; no process selected; exclusive existing marker forbids relaunch'))
print(json.dumps(dict(scope='real synthetic owned files; fsync failure injected; no process constructor or Native API',cases=results)))
