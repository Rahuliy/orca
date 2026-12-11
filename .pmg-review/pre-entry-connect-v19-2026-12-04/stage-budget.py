import os,stat
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v19-2026-12-04';B=W/'.pmg-review/pre-entry-connect-v19-2026-12-04'
def sizes(roots):
 return [s.st_size for root in roots for directory,dirs,files in os.walk(root,followlinks=False) for name in files+[n for n in dirs if (Path(directory)/n).is_symlink()] for s in [(Path(directory)/name).lstat()] if stat.S_ISREG(s.st_mode) or stat.S_ISLNK(s.st_mode)]
def guard(extra=0):
 roots=[R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,20)]+[W/'.pmg-review'];v=sizes(roots);reviews=[p for p in R.glob('pmg-v*-*review-2026-12-04.*') if p.is_file() and not p.is_symlink()];used=sum(v)+sum(p.stat().st_size for p in reviews);own=sum(sizes([P,B]));new=max(own,used-46741594);free=min(os.statvfs(p).f_bavail*os.statvfs(p).f_frsize for p in (W,P))
 if free<5375135956 or used+extra+524288+8388608>67108864 or new+extra>1048576 or max(v,default=0)>8388608:raise ValueError('v19 fresh preparation/metadata resource HOLD; no request/launch')
 return dict(free=free,cumulative=used,own=own,newSinceEntry=new,prospective=extra,outstandingWorkerReservation=524288,nativeHeadroom=8388608,stageCap=1048576,largest=max(v,default=0))
