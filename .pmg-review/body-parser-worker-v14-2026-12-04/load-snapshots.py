import hashlib,json,types
from pathlib import Path
def load(snapshots=None,pins=None):
    base=Path(__file__).resolve().parent
    pins=json.loads((base/'SOURCE-PINS.json').read_bytes()) if pins is None else pins
    expected={'directory-publication.py','durable-recorder.py','metadata-core.py','metadata-store.py','worker-controller.py','worker-caller.py'}
    if set(pins)!=expected:raise ValueError('exact snapshot map required')
    snapshots={name:(base/name).read_bytes() for name in pins} if snapshots is None else {name:snapshots[name] for name in pins}
    for name,value in snapshots.items():
        if hashlib.sha256(value).hexdigest()!=pins[name]:raise ValueError('snapshot binding refused')
    def module(name,bindings={}):
        result=types.ModuleType(name.replace('-','_'));result.__file__=str(base/name);result.__dict__.update(bindings)
        exec(compile(snapshots[name],result.__file__,'exec'),result.__dict__);return result
    publication=module('directory-publication.py')
    recorder=module('durable-recorder.py',{'PUBLICATION':publication})
    core=module('metadata-core.py');store=module('metadata-store.py',{'RECORDER':recorder})
    worker=module('worker-controller.py')
    caller=module('worker-caller.py',{'RECORDER':recorder,'CONTROLLER':worker})
    return dict(publication=publication,recorder=recorder,core=core,store=store,worker=worker,caller=caller,snapshots=snapshots)
