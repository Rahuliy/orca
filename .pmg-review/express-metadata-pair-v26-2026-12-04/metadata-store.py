"""Exclusive owned public-response receipts; no executor or request logic."""
if 'BOUND' not in globals() or 'PUBLICATION' not in globals():raise ValueError('verified loader required')
import hashlib,json,os,stat
class Store:
 def __init__(self,path,intent):
  self.path=path;self.intent=intent;self.consumed=False;self.failed=False;self.slot=None;self.directory=None;BOUND.guard(16384);self.publication=PUBLICATION.publish(path,intent);self.directory=path.lstat()
  self.slot=os.open(path/'status.bin',os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);self.slot_identity=os.fstat(self.slot);self.write_all(self.slot,b'\0'*8192);os.fsync(self.slot);self.sync_directory();self.status(dict(state='unknown',relaunchAllowed=False))
 def write_all(self,fd,value):
  at=0
  while at<len(value):
   n=os.pwrite(fd,value[at:],at)
   if n<=0:raise OSError('zero metadata write')
   at+=n
 def sync_directory(self):
  fd=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
  try:
   s=os.fstat(fd);now=self.path.lstat()
   if (s.st_dev,s.st_ino)!=(self.directory.st_dev,self.directory.st_ino) or (now.st_dev,now.st_ino)!=(s.st_dev,s.st_ino) or s.st_uid!=501 or stat.S_IMODE(s.st_mode)!=0o700:raise ValueError('STORE_DIRECTORY_IDENTITY')
   os.fsync(fd)
  finally:os.close(fd)
 def status(self,value):
  try:return self._status(value)
  except BaseException:self.failed=True;raise
 def _status(self,value):
  body=json.dumps(dict(value,intent=self.intent),sort_keys=True,separators=(',',':')).encode();envelope=json.dumps(dict(payload=body.decode(),sha256=hashlib.sha256(body).hexdigest()),sort_keys=True,separators=(',',':')).encode()
  if len(envelope)>8191:raise ValueError('STORE_STATUS_CAP')
  block=envelope+b'\n'+b'\0'*(8191-len(envelope));self.write_all(self.slot,block);os.fsync(self.slot);s=(self.path/'status.bin').lstat()
  if (s.st_dev,s.st_ino,s.st_size)!=(self.slot_identity.st_dev,self.slot_identity.st_ino,8192) or os.pread(self.slot,8192,0)!=block:raise ValueError('STORE_STATUS_READBACK')
 def persist(self,name,data,cap):
  if name not in ('response.json','http-terminal.json') or len(data)>cap:raise ValueError('STORE_NAME_OR_CAP')
  BOUND.guard(len(data));fd=None
  try:
   self.sync_directory();fd=os.open(self.path/name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
   identity=os.fstat(fd);self.write_all(fd,data);os.fsync(fd);current=(self.path/name).lstat()
   if identity.st_uid!=501 or identity.st_nlink!=1 or (current.st_dev,current.st_ino)!=(identity.st_dev,identity.st_ino) or not stat.S_ISREG(current.st_mode) or os.pread(fd,len(data)+1,0)!=data:raise ValueError('STORE_READBACK')
   self.sync_directory()
  except BaseException:self.failed=True;raise
  finally:
   if fd is not None:os.close(fd)
 def begin(self,value):BOUND.guard(262144+16384);self.status(dict(value,phase='before-one-get'))
 def response(self,value):self.persist('response.json',value,262144)
 def finish(self,value):
  self.status(value);self.persist('http-terminal.json',json.dumps(value,sort_keys=True,separators=(',',':')).encode(),8192)
  if self.failed:raise OSError('STORE_UNCONFIRMED')
 def close(self):
  if self.slot is not None:os.close(self.slot);self.slot=None
