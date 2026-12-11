"""One finite pathname inventory; stage totals never walk the filesystem again."""
import hashlib,json,os,stat
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v28-2026-12-04';B=W/'.pmg-review/reserved-observation-v28-2026-12-04'
OLD=R/'pmg-native-fixed-action-v27-2026-12-04';OLD_SOURCE=W/'.pmg-review/express-metadata-accounting-v27-2026-12-04'
class Hold(ValueError):
 def __init__(self,code,step,path=None,count=None):
  self.diagnostic=dict(code=code,step=step,pathSHA256=hashlib.sha256(os.fsencode(path)).hexdigest() if path else None,inventoryEntries=count);super().__init__(code)
def within(path,root):return path==root or root in path.parents
def row(path):
 path=Path(path)
 try:
  before=path.lstat();kind='symlink' if stat.S_ISLNK(before.st_mode) else 'regular' if stat.S_ISREG(before.st_mode) else 'unsupported'
  if kind=='unsupported':raise Hold('INVENTORY_KIND','I20-stat',path)
  size=len(os.fsencode(os.readlink(path))) if kind=='symlink' else before.st_size;after=path.lstat()
  if (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns):raise Hold('INVENTORY_CHANGED','I20-stat',path)
  return dict(path=path,size=size,kind=kind,device=before.st_dev,inode=before.st_ino)
 except OSError:raise Hold('INVENTORY_UNAVAILABLE','I20-stat',path)
def collect(roots,external,walk=os.walk):
 entries={}
 def add(path):
  value=row(path);previous=entries.get(value['path'])
  if previous is not None and previous!=value:raise Hold('INVENTORY_CHANGED','I20-duplicate',path,len(entries))
  entries[value['path']]=value
  if len(entries)>10000:raise Hold('INVENTORY_COUNT_CAP','I20-count',count=len(entries))
 for root in roots:
  try:root_info=Path(root).lstat()
  except OSError:raise Hold('INVENTORY_ROOT_UNAVAILABLE','I10-root',root)
  if not stat.S_ISDIR(root_info.st_mode):raise Hold('INVENTORY_ROOT_KIND','I10-root',root)
  def denied(error):raise Hold('INVENTORY_WALK_UNAVAILABLE','I20-walk',getattr(error,'filename',None))
  for directory,dirs,files in walk(root,followlinks=False,onerror=denied):
   for name in files+[name for name in dirs if (Path(directory)/name).is_symlink()]:add(Path(directory)/name)
 for path in external:add(path)
 return entries
def coordinate():
 path=OLD_SOURCE/'COORDINATION-PINS.json';data=path.read_bytes()
 if hashlib.sha256(data).hexdigest()!='6f7d8e58760e7949ed3efbbec0848110de5df76f8d4a5c5fb0cbdcfb93a71c12':raise Hold('COORDINATION_MAP','I10-coordination')
 rows=json.loads(data)['files'];expected={Path(x['path']) for x in rows}
 if len(rows)!=30 or expected!=set(R.glob('pmg*spec*.md')):raise Hold('COORDINATION_SET','I10-coordination')
 for expected_row in rows:
  path=Path(expected_row['path']);fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
  try:
   s=os.fstat(fd)
   if not stat.S_ISREG(s.st_mode) or s.st_size>16384:raise Hold('COORDINATION_KIND_CAP','I10-coordination',path)
   body=os.pread(fd,16385,0);n=path.lstat()
   if (s.st_dev,s.st_ino,s.st_size)!=(n.st_dev,n.st_ino,n.st_size) or (s.st_dev,s.st_ino,len(body),hashlib.sha256(body).hexdigest())!=(expected_row['device'],expected_row['inode'],expected_row['bytes'],expected_row['sha256']):raise Hold('COORDINATION_CHANGED','I10-coordination',path)
  finally:os.close(fd)
 return expected
def roots():return [R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,29)]+[W/'.pmg-review',R/'pmg-sdk-environment-original-probe-2026-12-04']
def classify(entries,allowed,external,layout):
 totals=dict(history=0,oldSource=0,oldNested=0,core=0,static=0,v28=0)
 for path,value in entries.items():
  if path not in external and not any(within(path,root) for root in allowed):raise Hold('MEMBERSHIP_OUTSIDE_ROOTS','I30-classify',path,len(entries))
  effect=None
  for key in ['core','static']:
   names={key+'-'+name for name in ['caller.intent.json','caller.status.bin','caller.capture.bin','ingress.intent.json','ingress.status.bin','independent-review.json','execution-selection.json']};names.add('metadata-'+key+'.intent.json')
   if path.parent==layout['oldReport'] and path.name in names or within(path,layout['oldReport']/('metadata-'+key)):effect=key
  if effect:totals[effect]+=value['size']
  elif any(within(path,root) for root in layout['new']):totals['v28']+=value['size']
  elif any(within(path,root) for root in layout['oldSource']):
   totals['oldSource']+=value['size']
   if any(within(path,root) for root in layout['oldNested']):totals['oldNested']+=value['size']
  else:totals['history']+=value['size']
 return totals
def registered_admission(entries,baseline,write_caps,allowed,external,reserved):
 if any(type(cap) is not int or cap<0 for cap in write_caps.values()) or sum(write_caps.values())>reserved:raise Hold('UNRESERVED_WRITE_CAP','I15-reservation')
 for path in write_caps:
  if path not in external and not any(within(path,root) for root in allowed):raise Hold('MEMBERSHIP_OUTSIDE_ROOTS','I15-reservation',path,len(entries))
 for path,value in entries.items():
  if path not in baseline and path not in write_caps:raise Hold('UNREGISTERED_PUBLICATION','I30-admission',path,len(entries))
  if path in write_caps and value['size']>write_caps[path]:raise Hold('REGISTERED_FILE_CAP','I30-admission',path,len(entries))
 return True
def ledger(entries,totals,free,extra=0):
 if type(extra) is not int or extra<0:raise Hold('RESERVATION_ARGUMENT','I40-budget')
 used=sum(x['size'] for x in entries.values());remaining=dict(oldSource=786432-totals['oldSource'],oldNested=155648-totals['oldNested'],core=524288-totals['core'],static=524288-totals['static'],v28=262144-totals['v28']-extra)
 projected=used+extra+remaining['oldSource']+remaining['core']+remaining['static']+remaining['v28']+321438+478623+267488+524288+8388608+8192
 if min(remaining.values())<0 or free<5375135956 or projected>67108864 or max((x['size'] for x in entries.values()),default=0)>8388608:raise Hold('RESOURCE_HOLD','I40-budget',count=len(entries))
 return dict(cumulative=used,totals=totals,remaining=remaining,free=free,projected=projected,cap=67108864,countedPaths=len(entries),oldCarry=321438,oldArchive=478623,oldMetadata=267488,Worker=524288,native=8388608,relay=8192)
def guard(extra=0):
 allowed=roots();specs=coordinate();external=specs|set(R.glob('pmg-v*-*review-2026-12-04.*'));entries=collect(allowed,external)
 layout=dict(oldReport=OLD,new=[P,B],oldSource=[OLD,OLD_SOURCE,R/'pmg-native-fixed-action-v26-2026-12-04',W/'.pmg-review/express-metadata-pair-v26-2026-12-04'],oldNested=[OLD,OLD_SOURCE])
 if len({path.stat().st_dev for path in [W,P,B]})!=1:raise Hold('VOLUME_CHANGED','I40-budget')
 totals=classify(entries,allowed,external,layout);free=min(os.statvfs(path).f_bavail*os.statvfs(path).f_frsize for path in [W,P]);result=ledger(entries,totals,free,extra)
 result.update(coordinationFiles=len(specs),coordinationBytes=sum(entries[path]['size'] for path in specs),sameVolumeDevice=P.stat().st_dev)
 return result
