import os,stat
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action')
R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews')
P=R/'pmg-native-fixed-action-v17-2026-12-04'
B=W/'.pmg-review/source-qualification-v17-2026-12-04'
def sizes(roots):
    return [info.st_size for root in roots for directory,_,files in os.walk(root,followlinks=False)
        for name in files for info in [(Path(directory)/name).lstat()] if stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode)]
def guard(extra=0):
    roots=[R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,18)]+[W/'.pmg-review']
    values=sizes(roots);reviews=sorted(x for x in R.glob('pmg-v*-*review-2026-12-04.*') if x.is_file() and not x.is_symlink())
    cumulative=sum(values)+sum(x.stat().st_size for x in reviews)
    own=sum(sizes([P,B]));new=max(own,cumulative-45256361)
    free=min(os.statvfs(root).f_bavail*os.statvfs(root).f_frsize for root in (W,P))
    if free<5375135956 or cumulative+extra+8388608>67108864 or new+extra>2097152 or max(values,default=0)>8388608:
        raise RuntimeError('v17 preparation resource HOLD; no launch/relaunch')
    return dict(free=free,cumulative=cumulative,successor=own,newSinceEntry=new,largest=max(values,default=0),prospective=extra,includesSymlinkPayloadBytes=True,standaloneReviews=[str(x) for x in reviews])
