import os,stat,json,hashlib
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v27-2026-12-04';B=W/'.pmg-review/express-metadata-accounting-v27-2026-12-04'
COORDINATION_SHA256='6f7d8e58760e7949ed3efbbec0848110de5df76f8d4a5c5fb0cbdcfb93a71c12'
def paths(root):return [Path(d)/n for d,ds,fs in os.walk(root,followlinks=False) for n in fs+[n for n in ds if (Path(d)/n).is_symlink()]]
def _checked(path,cap):
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  s=os.fstat(fd)
  if not stat.S_ISREG(s.st_mode) or s.st_size>cap:raise ValueError('COORDINATION_KIND_CAP')
  data=b''
  while len(data)<=cap:
   part=os.read(fd,min(65536,cap+1-len(data)))
   if not part:break
   data+=part
  key=lambda q:(q.st_dev,q.st_ino,q.st_size,q.st_mtime_ns)
  if len(data)!=s.st_size or key(s)!=key(os.fstat(fd)) or key(s)!=key(Path(path).lstat()):raise ValueError('COORDINATION_CHANGED')
  return data,s
 finally:os.close(fd)
def _coordination():
 raw,_=_checked(B/'COORDINATION-PINS.json',16384)
 if hashlib.sha256(raw).hexdigest()!=COORDINATION_SHA256:raise ValueError('COORDINATION_MAP_CHANGED')
 doc=json.loads(raw);rows=doc['files'];expected={Path(q['path']) for q in rows}
 if len(rows)!=30 or len(expected)!=30 or expected!=set(R.glob('pmg*spec*.md')):raise ValueError('COORDINATION_SET_CHANGED')
 for q in rows:
  data,s=_checked(Path(q['path']),8388608)
  if (s.st_dev,s.st_ino,len(data),hashlib.sha256(data).hexdigest())!=(q['device'],q['inode'],q['bytes'],q['sha256']):raise ValueError('COORDINATION_IDENTITY_CHANGED')
 return expected
def _ledger(allpaths,ownpaths,newpaths,sizes,free,extra=0,effect=None):
 if effect not in (None,'core','static') or type(extra) is not int or extra<0:raise ValueError('RESOURCE_ARGUMENT')
 allpaths=set(allpaths);ownpaths=set(ownpaths);newpaths=set(newpaths)
 if not newpaths<=ownpaths<=allpaths:raise ValueError('RESOURCE_ROOT_MEMBERSHIP')
 used=sum(sizes[p] for p in allpaths);own=sum(sizes[p] for p in ownpaths);new=sum(sizes[p] for p in newpaths);actual={}
 for key in ['core','static']:
  names={key+'-'+n for n in ['caller.intent.json','caller.status.bin','caller.capture.bin','ingress.intent.json','ingress.status.bin','independent-review.json','execution-selection.json']};names.add('metadata-'+key+'.intent.json')
  actual[key]=sum(sizes[p] for p in newpaths if p.parent==P and p.name in names or P/('metadata-'+key) in p.parents)
 source=own-sum(actual.values());newsource=new-sum(actual.values());remaining_source=786432-source-(extra if effect is None else 0);remaining_new=155648-newsource-(extra if effect is None else 0);remaining={key:524288-actual[key]-(extra if effect==key else 0) for key in actual};projected=used+extra+remaining_source+sum(remaining.values())+321438+478623+267488+524288+8388608+8192
 if free<5375135956 or remaining_source<0 or remaining_new<0 or min(remaining.values())<0 or max(sizes.values(),default=0)>8388608 or projected>67108864:raise ValueError('RESOURCE_HOLD')
 return dict(free=free,cumulative=used,combinedOwn=own,combinedSource=source,sourceCap=786432,remainingSource=remaining_source,successorOwn=new,successorSource=newsource,successorCap=155648,remainingSuccessor=remaining_new,actualEffects=actual,remainingEffects=remaining,previousV25Carry=321438,oldArchive=478623,oldMetadata=267488,Worker=524288,native=8388608,relay=8192,projectedWithWholePreparationAndBothEffects=projected,globalCap=67108864,countedPaths=len(allpaths))
def guard(extra=0,effect=None):
 roots=[R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,28)]+[W/'.pmg-review',R/'pmg-sdk-environment-original-probe-2026-12-04']
 coordinate=_coordination();standalone=set(R.glob('pmg-v*-*review-2026-12-04.*'));allpaths=set(p for root in roots for p in paths(root))|standalone|coordinate
 oldP=R/'pmg-native-fixed-action-v26-2026-12-04';oldB=W/'.pmg-review/express-metadata-pair-v26-2026-12-04';newpaths=set(paths(P)+paths(B));ownpaths=set(paths(oldP)+paths(oldB))|newpaths;sizes={p:p.lstat().st_size for p in allpaths|ownpaths}
 devices={p.stat().st_dev for p in [W,P,B]}
 if len(devices)!=1:raise ValueError('RESOURCE_VOLUME_CHANGED')
 free=min(os.statvfs(p).f_bavail*os.statvfs(p).f_frsize for p in [W,P])
 result=_ledger(allpaths,ownpaths,newpaths,sizes,free,extra,effect);result.update(coordinationFiles=len(coordinate),coordinationBytes=sum(sizes[p] for p in coordinate),sameVolumeDevice=next(iter(devices)))
 return result
