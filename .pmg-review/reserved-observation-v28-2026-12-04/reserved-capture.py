"""Original fixed receipt slots; observation never calls the admission monitor."""
import hashlib,json,os,stat
from pathlib import Path
CAPTURE=16384;STATUS=8192;INTENT=4096;RESERVATION=28672
def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':')).encode()
def digest(value):return hashlib.sha256(value).hexdigest()
def write_all(fd,data,offset=0):
 at=0
 while at<len(data):
  size=os.pwrite(fd,data[at:],offset+at)
  if size<=0:raise OSError('ZERO_RESERVED_WRITE')
  at+=size
class Capture:
 def __init__(self,root,intent,admission):
  self.root=Path(root);self.fds={};self.identities={};self.frames=[];self.offset=0;self.failed=False;self.ready=False;self.intentConfirmed=False;self.used=False
  admission(RESERVATION)
  self.directory=self.root.lstat()
  for path in [self.root,self.root.parent]:
   fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
   try:
    s=os.fstat(fd)
    if path==self.root and (s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o700):raise ValueError('PRIVATE_RESERVATION_ANCHOR')
    os.fsync(fd)
   finally:os.close(fd)
  body=encoded(dict(intent,state='unknown',relaunchAllowed=False,reservedFiles={'intent.json':INTENT,'status.bin':STATUS,'capture.bin':CAPTURE}))
  if len(body)>INTENT:raise ValueError('INTENT_CAP')
  fd=os.open(self.root/'intent.json',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
  try:
   identity=os.fstat(fd);write_all(fd,body);os.fsync(fd);current=(self.root/'intent.json').lstat()
   if identity.st_uid!=os.getuid() or identity.st_nlink!=1 or (identity.st_dev,identity.st_ino)!=(current.st_dev,current.st_ino) or os.pread(fd,len(body)+1,0)!=body:raise OSError('INTENT_IDENTITY_READBACK')
  finally:os.close(fd)
  self.sync();self.intentConfirmed=True
  try:
   for name,cap in [('status.bin',STATUS),('capture.bin',CAPTURE)]:
    fd=os.open(self.root/name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);self.fds[name]=fd;self.identities[name]=os.fstat(fd);write_all(fd,b'\0'*cap);os.fsync(fd)
   self.sync();self.record(dict(state='unknown',step='C00-reserved',relaunchAllowed=False));self.ready=True
  except BaseException:self.failed=True;self.close();raise
 def sync(self):
  fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
  try:
   s=os.fstat(fd)
   if (s.st_dev,s.st_ino)!=(self.directory.st_dev,self.directory.st_ino):raise ValueError('RESERVED_DIRECTORY_IDENTITY')
   os.fsync(fd)
  finally:os.close(fd)
 def verify(self,name,size):
  now=(self.root/name).lstat();initial=self.identities[name];directory=self.root.lstat()
  if (directory.st_dev,directory.st_ino)!=(self.directory.st_dev,self.directory.st_ino) or not stat.S_ISREG(now.st_mode) or (now.st_dev,now.st_ino,now.st_size)!=(initial.st_dev,initial.st_ino,size):raise ValueError('RESERVED_SLOT_IDENTITY')
 def record(self,value):
  try:
   body=encoded(dict(value,frames=self.frames,relaunchAllowed=False));envelope=encoded(dict(payload=body.decode(),sha256=digest(body)))
   if len(envelope)>STATUS-1:raise ValueError('RESERVED_STATUS_CAP')
   block=envelope+b'\n'+b'\0'*(STATUS-1-len(envelope));fd=self.fds['status.bin'];write_all(fd,block);os.fsync(fd);self.verify('status.bin',STATUS)
   if os.pread(fd,STATUS,0)!=block:raise OSError('RESERVED_STATUS_READBACK')
  except BaseException:self.failed=True;raise
 def capture(self,name,value):
  try:
   if name not in ('stdout','stderr') or self.offset+len(value)>CAPTURE or len(self.frames)>=128:raise ValueError('RESERVED_CAPTURE_CAP')
   if not value:return
   fd=self.fds['capture.bin'];write_all(fd,value,self.offset);os.fsync(fd);self.verify('capture.bin',CAPTURE)
   if os.pread(fd,len(value),self.offset)!=value:raise OSError('RESERVED_CAPTURE_READBACK')
   self.frames.append([name,self.offset,len(value)]);self.offset+=len(value)
  except BaseException:self.failed=True;raise
 def close(self):
  for fd in self.fds.values():
   try:os.close(fd)
   except OSError:self.failed=True
  self.fds={}
def recover(root):
 # File visibility cannot reconstruct an original wait or confirm a terminal write.
 return dict(state='unknown',relaunchAllowed=False)
