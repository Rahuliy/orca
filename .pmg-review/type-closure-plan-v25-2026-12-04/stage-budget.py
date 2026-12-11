import os,stat
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v25-2026-12-04';B=W/'.pmg-review/type-closure-plan-v25-2026-12-04'
def paths(root):return [Path(d)/n for d,ds,fs in os.walk(root,followlinks=False) for n in fs+[n for n in ds if (Path(d)/n).is_symlink()]]
def guard(extra=0):
 roots=[R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,26)]+[W/'.pmg-review',R/'pmg-sdk-environment-original-probe-2026-12-04']
 allpaths=[p for root in roots for p in paths(root)]+[p for p in R.glob('pmg-v*-*review-2026-12-04.*') if p.is_file() and not p.is_symlink()];used=sum(p.lstat().st_size for p in allpaths);own=sum(p.lstat().st_size for root in [P,B] for p in paths(root));free=min(os.statvfs(p).f_bavail*os.statvfs(p).f_frsize for p in [W,P]);remaining=524288-own-extra;projected=used+extra+remaining+478623+267488+524288+8388608+8192
 if free<5375135956 or remaining<0 or max((p.lstat().st_size for p in allpaths),default=0)>8388608 or projected>67108864:raise ValueError('RESOURCE_HOLD')
 return dict(free=free,cumulative=used,own=own,stageCap=524288,remainingAfterProspective=remaining,unusedArchive=478623,oldMetadata=267488,Worker=524288,native=8388608,relay=8192,projectedWithWholeStage=projected,globalCap=67108864,countedPaths=len(allpaths))
