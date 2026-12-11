import os,stat
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action')
R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews')
P=R/'pmg-native-fixed-action-v15-2026-12-04'
A=W/'.pmg-review/body-parser-archive-v15-2026-12-04'
B=W/'.pmg-review/file-worker-v15-2026-12-04'
def sizes(roots):
    return [info.st_size for root in roots for directory,_,files in os.walk(root,followlinks=False)
        for name in files for info in [(Path(directory)/name).lstat()] if stat.S_ISREG(info.st_mode)]
def guard(extra=0):
    roots=[R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,16)]+[W/'.pmg-review']
    values=sizes(roots)
    reviews=[x for x in R.glob('pmg-v*-*review-2026-12-04.*') if x.is_file() and not x.is_symlink()]
    cumulative=sum(values)+sum(x.stat().st_size for x in reviews)
    successor=sum(sizes([P,A,B]));new=max(successor,cumulative-42120666)
    free=min(os.statvfs(path).f_bavail*os.statvfs(path).f_frsize for path in (W,P))
    if free<5375135956 or cumulative+extra+8388608>67108864 or new+extra>2097152 or max(values,default=0)>8388608:
        raise RuntimeError('PMG protected resource HOLD; no launch/relaunch')
    return dict(free=free,cumulative=cumulative,successor=successor,newSinceEntry=new,largest=max(values,default=0),prospective=extra,standaloneReviews=[str(x) for x in sorted(reviews)])
