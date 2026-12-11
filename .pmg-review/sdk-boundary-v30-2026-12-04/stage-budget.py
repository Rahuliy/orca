"""Source-only v30 charge over the accepted single inventory and held inert reserve."""
import hashlib,json,os,types
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v30-2026-12-04';B=W/'.pmg-review/sdk-boundary-v30-2026-12-04';V29=R/'pmg-native-fixed-action-v29-2026-12-04';S29=W/'.pmg-review/sdk-inert-binding-v29-2026-12-04';S28=W/'.pmg-review/reserved-observation-v28-2026-12-04'
def guard(extra=0,effect=False):
 if type(extra) is not int or extra<0:raise ValueError('RESOURCE_ARGUMENT')
 raw=(R/'pmg-native-fixed-action-v28-2026-12-04/MANIFEST.json').read_bytes()
 if hashlib.sha256(raw).hexdigest()!='c3f2440f3244970bea5e1878b541fa1625b97b30e570c1884ff6fcccb233ceee':raise ValueError('INVENTORY_MANIFEST')
 expected=next(row['sha256'] for row in json.loads(raw)['files'] if row['root']=='source' and row['path']=='coherent-inventory.py');data=(S28/'coherent-inventory.py').read_bytes()
 if hashlib.sha256(data).hexdigest()!=expected:raise ValueError('INVENTORY_SOURCE')
 m=types.ModuleType('verified_inventory');exec(compile(data,str(S28/'coherent-inventory.py'),'exec'),m.__dict__);allowed=m.roots()+[V29,P];specs=m.coordinate();external=specs|set(R.glob('pmg-v*-*review-2026-12-04.*'));entries=m.collect(allowed,external)
 layout=dict(oldReport=m.OLD,new=[m.P,m.B],oldSource=[m.OLD,m.OLD_SOURCE,R/'pmg-native-fixed-action-v26-2026-12-04',W/'.pmg-review/express-metadata-pair-v26-2026-12-04'],oldNested=[m.OLD,m.OLD_SOURCE]);totals=m.classify(entries,allowed,external,layout);free=min(os.statvfs(root).f_bavail*os.statvfs(root).f_frsize for root in [W,P]);old=m.ledger(entries,totals,free)
 effect_names={V29/name for name in ['independent-review.json','execution-selection.json','native-actual/intent.json','native-actual/status.bin','native-actual/capture.bin','native-actual/readback.json']};control=sum(row['size'] for path,row in entries.items() if path in effect_names);source29=sum(row['size'] for path,row in entries.items() if (m.within(path,V29) or m.within(path,S29)) and path not in effect_names);source30=sum(row['size'] for path,row in entries.items() if m.within(path,P) or m.within(path,B));remaining29=262144-source29;remaining30=131072-source30-(extra if not effect else 0);remaining_control=65536-control-(extra if effect else 0);projection=old['projected']+extra+remaining29+remaining30+remaining_control
 if min(remaining29,remaining30,remaining_control)<0 or projection>67108864 or len({root.stat().st_dev for root in [W,P,B]})!=1:raise ValueError('V30_RESOURCE_HOLD')
 return dict(cumulative=old['cumulative'],v30Source=source30,v30Cap=131072,v30Remaining=remaining30,v29Remaining=remaining29,inertControlSpent=control,inertControlRemaining=remaining_control,old=old,fullProjection=projection,globalCap=67108864,free=free,coordinationFiles=len(specs),coordinationBytes=sum(entries[path]['size'] for path in specs),device=P.stat().st_dev)
