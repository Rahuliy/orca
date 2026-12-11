import os,stat
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action');R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews');P=R/'pmg-native-fixed-action-v26-2026-12-04';B=W/'.pmg-review/express-metadata-pair-v26-2026-12-04'
def paths(root):return [Path(d)/n for d,ds,fs in os.walk(root,followlinks=False) for n in fs+[n for n in ds if (Path(d)/n).is_symlink()]]
def guard(extra=0,effect=None):
 if effect not in (None,'core','static'):raise ValueError('EFFECT_UNSELECTED')
 roots=[R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,27)]+[W/'.pmg-review',R/'pmg-sdk-environment-original-probe-2026-12-04']
 allpaths=[p for root in roots for p in paths(root)]+[p for p in R.glob('pmg-v*-*review-2026-12-04.*') if p.is_file() and not p.is_symlink()];ownpaths=paths(P)+paths(B);sizes={p:p.lstat().st_size for p in set(allpaths+ownpaths)};used=sum(sizes[p] for p in allpaths);own=sum(sizes[p] for p in ownpaths);actual={}
 for key in ['core','static']:
  names={key+'-'+n for n in ['caller.intent.json','caller.status.bin','caller.capture.bin','ingress.intent.json','ingress.status.bin','independent-review.json','execution-selection.json']};names.add('metadata-'+key+'.intent.json');actual[key]=sum(sizes[p] for p in ownpaths if p.parent==P and p.name in names or P/('metadata-'+key) in p.parents)
 source=own-sum(actual.values());remaining_source=786432-source-(extra if effect is None else 0);remaining={key:524288-actual[key]-(extra if effect==key else 0) for key in actual};projected=used+extra+remaining_source+sum(remaining.values())+321438+478623+267488+524288+8388608+8192;free=min(os.statvfs(p).f_bavail*os.statvfs(p).f_frsize for p in [W,P])
 if free<5375135956 or remaining_source<0 or min(remaining.values())<0 or max(sizes.values(),default=0)>8388608 or projected>67108864:raise ValueError('RESOURCE_HOLD')
 return dict(free=free,cumulative=used,own=own,source=source,sourceCap=786432,remainingSource=remaining_source,actualEffects=actual,remainingEffects=remaining,previousV25Carry=321438,oldArchive=478623,oldMetadata=267488,Worker=524288,native=8388608,relay=8192,projectedWithWholePreparationAndBothEffects=projected,globalCap=67108864)
