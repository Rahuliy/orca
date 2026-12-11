import hashlib,json,os
from pathlib import Path
if 'RECORDER' not in globals():raise ValueError('verified recorder snapshot required')
class Store:
    def __init__(self,path,intent,source_sha,selection_sha):
        self.path=Path(path);self.consumed=False;self.failed=False;self.source_sha=source_sha;self.selection_sha=selection_sha
        self.recorder=RECORDER.Recorder(path,intent)
    def begin(self,value):
        RECORDER.resource_guard(262144+8192+196608)
        if not self.recorder.update(dict(phase='before-one-public-request',**value)):raise OSError('pre-request persistence unknown')
    def persist(self,name,data,cap):
        if name not in ('response.json','http-terminal.json') or len(data)>cap:raise ValueError('finite metadata output bound')
        RECORDER.resource_guard(len(data));self.recorder.verify_directory()
        fd=os.open(self.path/name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        try:
            before=os.fstat(fd);self.recorder.write_all(fd,data,0);os.fsync(fd)
            after=(self.path/name).lstat()
            if (before.st_dev,before.st_ino)!=(after.st_dev,after.st_ino) or os.pread(fd,len(data)+1,0)!=data:raise ValueError('metadata identity/readback mismatch')
            self.recorder.sync_directory()
        except BaseException:self.failed=True;raise
        finally:os.close(fd)
    def response(self,data):self.persist('response.json',data,262144)
    def finish(self,value):
        if not self.recorder.update(value):self.failed=True
        self.persist('http-terminal.json',json.dumps(value,sort_keys=True,separators=(',',':')).encode(),8192)
        if self.failed or self.recorder.failed:raise OSError('metadata persistence unknown')
    def close(self):self.recorder.close()
