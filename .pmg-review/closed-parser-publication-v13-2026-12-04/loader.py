import hashlib
import json
from pathlib import Path
import types

def load():
    base=Path(__file__).resolve().parent
    pins=json.loads((base/'SOURCE-PINS.json').read_bytes())
    if set(pins)!={'closed-prefix.py','strict-policy.py','composition.py'}:raise ValueError('unexpected helper map')
    snapshots={name:(base/name).read_bytes() for name in pins}
    for name,data in snapshots.items():
        if hashlib.sha256(data).hexdigest()!=pins[name]:raise ValueError('source binding refusal')
    prefix=types.ModuleType('v13_bound_prefix');prefix.__file__=str(base/'closed-prefix.py')
    exec(compile(snapshots['closed-prefix.py'],prefix.__file__,'exec'),prefix.__dict__)
    policy=types.ModuleType('v11_bound_policy');policy.__file__=str(base/'strict-policy.py')
    policy.PREFIX=prefix
    exec(compile(snapshots['strict-policy.py'],policy.__file__,'exec'),policy.__dict__)
    module=types.ModuleType('v11_bound_composition');module.__file__=str(base/'composition.py')
    module.POLICY=policy
    module.COMPOSITION_ID=hashlib.sha256(json.dumps(pins,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    exec(compile(snapshots['composition.py'],module.__file__,'exec'),module.__dict__)
    return module
