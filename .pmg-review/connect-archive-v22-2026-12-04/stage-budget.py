"""Logical bytes per pathname, including outstanding immutable reservations."""
import os,stat
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v22-2026-12-04';B=W/'.pmg-review/connect-archive-v22-2026-12-04'
def paths(root):
 return [Path(d)/n for d,ds,fs in os.walk(root,followlinks=False) for n in fs+[n for n in ds if (Path(d)/n).is_symlink()]]
def guard(extra=0,effect=False):
 roots=[R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,23)]+[W/'.pmg-review',R/'pmg-sdk-environment-original-probe-2026-12-04']
 allpaths=[p for root in roots for p in paths(root)]+[p for p in R.glob('pmg-v*-*review-2026-12-04.*') if p.is_file() and not p.is_symlink()]
 ownpaths=paths(P)+paths(B);effectnames={'caller.intent.json','caller.status.bin','caller.capture.bin','ingress.intent.json','ingress.status.bin','acquisition-intent.json','acquisition-terminal.json','execution-selection.json','independent-review.json'}
 cache={};transient=0
 def size(p):
  nonlocal transient
  if p in cache:return cache[p]
  try:n=p.lstat().st_size
  except FileNotFoundError:
   parent=p.parent
   if p.name!='.verified-input.partial' or parent.name!='actual-inspection' or P not in parent.parents or parent.lstat().st_uid!=501 or stat.S_IMODE(parent.lstat().st_mode)!=0o700:raise
   n=32768;transient+=n
  cache[p]=n;return n
 actual=sum(size(p) for p in ownpaths if p.parent==P and p.name in effectnames or P/'actual-inspection' in p.parents)
 used=sum(size(p) for p in allpaths);own=sum(size(p) for p in ownpaths);free=min(os.statvfs(p).f_bavail*os.statvfs(p).f_frsize for p in [W,P]);remaining=524288-actual-(extra if effect else 0)
 source=own-actual+(0 if effect else extra);projected=used+extra+remaining+267488+524288+8388608+8192
 if free<5375135956 or max((size(p) for p in allpaths),default=0)>8388608 or source>1048576 or remaining<0 or own+extra+remaining>1572864 or projected>67108864:raise ValueError('RESOURCE_HOLD')
 return dict(transientMissingCharged=transient,free=free,cumulative=used,paths=len(allpaths),own=own,source=source,futureArchive=524288,actualArchiveDrawn=actual,remainingArchive=remaining,oldMetadataHeld=267488,outstandingWorker=524288,nativeHeadroom=8388608,relay=8192,projected=projected,aggregateCap=67108864)
