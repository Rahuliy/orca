import hashlib,json,types
from pathlib import Path
def load():
    base=Path(__file__).resolve().parent
    pins=json.loads((base/'CALLER-SOURCE-PINS.json').read_bytes())
    if set(pins)!={'directory-publication.py','caller-successor.py'}:raise ValueError('unexpected caller helper map')
    snapshots={name:(base/name).read_bytes() for name in pins}
    for name,value in snapshots.items():
        if hashlib.sha256(value).hexdigest()!=pins[name]:raise ValueError('caller source binding refusal')
    publication=types.ModuleType('owned_publication');publication.__file__=str(base/'directory-publication.py')
    exec(compile(snapshots['directory-publication.py'],publication.__file__,'exec'),publication.__dict__)
    caller=types.ModuleType('inactive_caller');caller.__file__=str(base/'caller-successor.py');caller.PUBLICATION=publication
    exec(compile(snapshots['caller-successor.py'],caller.__file__,'exec'),caller.__dict__)
    return caller
