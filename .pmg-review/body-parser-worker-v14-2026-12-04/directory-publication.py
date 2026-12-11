"""Owned caller-output publication only; no executor or process API."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat

ANCHOR=Path('/Users/rahuliyer/.orca/bots/gordon/reviews')
PRIVATE_ROOT=ANCHOR/'pmg-native-fixed-action-v14-2026-12-04'

def inode(info):return (info.st_dev,info.st_ino)
def check_private(fd,path):
    current=Path(path).lstat();opened=os.fstat(fd)
    if (not stat.S_ISDIR(opened.st_mode) or not stat.S_ISDIR(current.st_mode)
        or inode(opened)!=inode(current) or opened.st_uid!=os.getuid()
        or stat.S_IMODE(opened.st_mode)!=0o700):raise ValueError('private owned directory identity required')

def publish(path,intent):
    path=Path(path)
    relative=path.relative_to(PRIVATE_ROOT)
    if not relative.parts or any(part in ('.','..') for part in relative.parts):raise ValueError('selected private subtree required')
    if not re.fullmatch('[a-z0-9-]{1,64}',path.name):raise ValueError('fixed private leaf name required')
    parent=os.open(ANCHOR,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    claim=None;child=None
    try:
        # Sync every existing required ancestor entry below the selected report anchor.
        current_path=ANCHOR
        for component in path.parent.relative_to(ANCHOR).parts:
            following=os.open(component,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent)
            try:
                current_path=current_path/component;check_private(following,current_path)
                if os.fstat(following).st_dev!=os.fstat(parent).st_dev:raise ValueError('publication volume mismatch')
                os.fsync(following);os.fsync(parent)
            except BaseException:os.close(following);raise
            os.close(parent);parent=following
        check_private(parent,path.parent)
        payload=json.dumps(dict(intent=intent,state='unknown',relaunchAllowed=False),sort_keys=True,separators=(',',':')).encode()
        if len(payload)>4096:raise ValueError('publication intent ceiling')
        claim_name=path.name+'.intent.json'
        claim=os.open(claim_name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=parent)
        owned=os.fstat(claim)
        if not stat.S_ISREG(owned.st_mode) or owned.st_uid!=os.getuid() or owned.st_nlink!=1:raise ValueError('private intent identity required')
        done=0
        while done<len(payload):
            count=os.write(claim,payload[done:])
            if count<=0:raise OSError('zero publication intent write')
            done+=count
        os.fsync(claim)
        if os.pread(claim,len(payload)+1,0)!=payload:raise ValueError('publication intent readback mismatch')
        if inode(os.stat(claim_name,dir_fd=parent,follow_symlinks=False))!=inode(owned):raise ValueError('publication intent replaced')
        os.fsync(parent)
        os.mkdir(path.name,mode=0o700,dir_fd=parent)
        child=os.open(path.name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent)
        check_private(child,path)
        os.fsync(child);os.fsync(parent)
        check_private(parent,path.parent);check_private(child,path)
        return dict(claimPath=str(path.parent/claim_name),claimSHA256=hashlib.sha256(payload).hexdigest(),
                    parentIdentity=inode(os.fstat(parent)),childIdentity=inode(os.fstat(child)),published=True)
    finally:
        for fd in (child,claim,parent):
            if fd is not None:os.close(fd)
