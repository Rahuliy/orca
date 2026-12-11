import os,stat
from pathlib import Path
W=Path('/Users/rahuliyer/orca/workspaces/orca/pmg-native-fixed-action')
R=Path('/Users/rahuliyer/.orca/bots/gordon/reviews')
P=R/'pmg-native-fixed-action-v17-2026-12-04'
B=W/'.pmg-review/source-qualification-v17-2026-12-04'
def sizes(roots):
    return [info.st_size for root in roots for directory,dirs,files in os.walk(root,followlinks=False)
        for name in files+[name for name in dirs if (Path(directory)/name).is_symlink()] for info in [(Path(directory)/name).lstat()] if stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode)]
def guard(extra=0):
    roots=[R/'pmg-native-fixed-action-2026-12-04',R/'pmg-native-fixed-action-correction-2026-12-04']+[R/f'pmg-native-fixed-action-v{i}-2026-12-04' for i in range(3,18)]+[W/'.pmg-review']
    values=sizes(roots);reviews=sorted(x for x in R.glob('pmg-v*-*review-2026-12-04.*') if x.is_file() and not x.is_symlink())
    cumulative=sum(values)+sum(x.stat().st_size for x in reviews)
    own=sum(sizes([P,B]));new=max(own,cumulative-45256361)
    free=min(os.statvfs(root).f_bavail*os.statvfs(root).f_frsize for root in (W,P))
    if free<5375135956 or cumulative+extra+8388608>67108864 or new+extra>2097152 or max(values,default=0)>8388608:
        raise RuntimeError('v17 preparation resource HOLD; no launch/relaunch')
    return dict(free=free,cumulative=cumulative,successor=own,newSinceEntry=new,largest=max(values,default=0),prospective=extra,includesSymlinkPayloadBytes=True,standaloneReviews=[str(x) for x in reviews])

def verify_history():
    import hashlib,json
    file=P/'history-before.json';data=file.read_bytes()
    if len(data)>1048576 or hashlib.sha256(data).hexdigest()!=HISTORY_SHA256:raise ValueError('frozen history map changed')
    rows=json.loads(data)
    if sum(x['bytes'] for x in rows)!=45256361:raise ValueError('history allocation mismatch')
    for row in rows:
        path=Path(row['path']);info=path.lstat()
        if row['kind']=='symlink':
            if not stat.S_ISLNK(info.st_mode):raise ValueError('history link replaced')
            value=os.readlink(path).encode()
        else:
            if not stat.S_ISREG(info.st_mode):raise ValueError('history file replaced')
            value=path.read_bytes()
        if len(value)!=row['bytes'] or hashlib.sha256(value).hexdigest()!=row['sha256']:raise ValueError('frozen history content changed')
    extra=(P/'history-directory-links.json').read_bytes()
    if hashlib.sha256(extra).hexdigest()!=HISTORY_LINKS_SHA256:raise ValueError('frozen directory links map changed')
    links=json.loads(extra)
    for row in links:
        path=Path(row['path'])
        if not stat.S_ISLNK(path.lstat().st_mode):raise ValueError('history directory link replaced')
        value=os.readlink(path).encode()
        if len(value)!=row['bytes'] or hashlib.sha256(value).hexdigest()!=row['sha256']:raise ValueError('history directory link changed')
    return dict(paths=len(rows)+len(links),bytes=sum(x['bytes'] for x in rows)+sum(x['bytes'] for x in links),sha256=HISTORY_SHA256,linksSHA256=HISTORY_LINKS_SHA256,conservativeNewCharge=sum(x['bytes'] for x in links))

HISTORY_SHA256='a844eade8ccf2935f75b41b13047ba8e293a89038453c8ff4d938f43136fd440'

HISTORY_LINKS_SHA256='39d2ae32b77f495ae7255b604969aa2d5ac22db3a7f67f0fcdde9fd27407385f'
