"""V29 uses the accepted finite inventory once, preserving every old remainder."""
import hashlib,json,os,types
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v29-2026-12-04';B=W/'.pmg-review/sdk-inert-binding-v29-2026-12-04';OLD=W/'.pmg-review/reserved-observation-v28-2026-12-04'
def inventory():
 path=OLD/'coherent-inventory.py';data=path.read_bytes();raw=(R/'pmg-native-fixed-action-v28-2026-12-04/MANIFEST.json').read_bytes()
 if hashlib.sha256(raw).hexdigest()!='c3f2440f3244970bea5e1878b541fa1625b97b30e570c1884ff6fcccb233ceee':raise ValueError('INVENTORY_MANIFEST_HOLD')
 manifest=json.loads(raw);pin=next(row for row in manifest['files'] if row['root']=='source' and row['path']=='coherent-inventory.py')
 if hashlib.sha256(data).hexdigest()!=pin['sha256']:raise ValueError('INVENTORY_SOURCE_HOLD')
 module=types.ModuleType('verified_inventory');exec(compile(data,str(path),'exec'),module.__dict__);return module
def guard(extra=0,effect=False):
 if type(extra) is not int or extra<0:raise ValueError('RESOURCE_ARGUMENT')
 module=inventory();allowed=module.roots()+[P];coordinate=module.coordinate();external=coordinate|set(R.glob('pmg-v*-*review-2026-12-04.*'));entries=module.collect(allowed,external)
 layout=dict(oldReport=module.OLD,new=[module.P,module.B],oldSource=[module.OLD,module.OLD_SOURCE,R/'pmg-native-fixed-action-v26-2026-12-04',W/'.pmg-review/express-metadata-pair-v26-2026-12-04'],oldNested=[module.OLD,module.OLD_SOURCE])
 old=module.classify(entries,allowed,external,layout);free=min(os.statvfs(root).f_bavail*os.statvfs(root).f_frsize for root in [W,P]);legacy=module.ledger(entries,old,free)
 selected=[(path,row) for path,row in entries.items() if module.within(path,P) or module.within(path,B)]
 effect_paths={P/'independent-review.json',P/'execution-selection.json',P/'native-actual/intent.json',P/'native-actual/status.bin',P/'native-actual/capture.bin',P/'native-actual/readback.json'}
 drawn=sum(row['size'] for path,row in selected if path in effect_paths);source=sum(row['size'] for path,row in selected)-drawn;remaining=262144-source-(extra if not effect else 0);control=65536-drawn-(extra if effect else 0);projected=legacy['projected']+extra+remaining+control
 if min(remaining,control)<0 or projected>67108864 or len({root.stat().st_dev for root in [W,P,B]})!=1:raise ValueError('V29_RESOURCE_HOLD')
 return dict(cumulative=legacy['cumulative'],v29Source=source,v29Ceiling=262144,v29Remaining=remaining,controlSpent=drawn,controlCeiling=65536,controlRemaining=control,old=legacy,fullProjection=projected,globalCap=67108864,free=free,coordinationFiles=len(coordinate),coordinationBytes=sum(entries[path]['size'] for path in coordinate),sameVolumeDevice=P.stat().st_dev)
