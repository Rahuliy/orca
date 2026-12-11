"""Bounded bytes-only load-command inspection; never loads a Mach-O image."""
import hashlib,os,struct
def inspect(path):
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
 try:
  before=os.fstat(fd);size=before.st_size
  def at(offset,count):
   if offset<0 or count<0 or offset+count>size:raise ValueError('MACHO_BOUND')
   data=os.pread(fd,count,offset)
   if len(data)!=count:raise ValueError('MACHO_SHORT')
   return data
  magic=at(0,4);slices=[]
  fat={b'\xca\xfe\xba\xbe':('>',False),b'\xbe\xba\xfe\xca':('<',False),b'\xca\xfe\xba\xbf':('>',True),b'\xbf\xba\xfe\xca':('<',True)}
  if magic in fat:
   endian,wide=fat[magic];count=struct.unpack(endian+'I',at(4,4))[0]
   if count>8:raise ValueError('MACHO_ARCH_CAP')
   width=32 if wide else 20
   for index in range(count):
    data=at(8+width*index,width);cpu,sub=struct.unpack(endian+'II',data[:8]);offset,length=struct.unpack(endian+('QQ' if wide else 'II'),data[8:24] if wide else data[8:16]);slices.append((cpu,sub,offset,length))
  else:slices=[(None,None,0,size)]
  output=[]
  for cpu,sub,offset,length in slices:
   header=at(offset,32);kind=header[:4]
   if kind not in (b'\xcf\xfa\xed\xfe',b'\xfe\xed\xfa\xcf'):output.append(dict(cpu=cpu,subtype=sub,offset=offset,bytes=length,status='unsupported-thin-magic',magic=kind.hex()));continue
   endian='<' if kind==b'\xcf\xfa\xed\xfe' else '>';_,actual_cpu,actual_sub,filetype,ncmds,sizeofcmds,flags,reserved=struct.unpack(endian+'8I',header)
   if ncmds>2048 or sizeofcmds>1048576 or 32+sizeofcmds>length:raise ValueError('MACHO_COMMAND_CAP')
   commands=at(offset+32,sizeofcmds);position=0;imports=[]
   for index in range(ncmds):
    if position+8>len(commands):raise ValueError('MACHO_COMMAND_BOUND')
    command,command_size=struct.unpack_from(endian+'II',commands,position)
    if command_size<8 or position+command_size>len(commands):raise ValueError('MACHO_COMMAND_SIZE')
    if command in (0xc,0x80000018,0x8000001f,0x80000023,0xe,0x8000001c):
     if command_size<12:raise ValueError('MACHO_STRING_BOUND')
     nameoffset=struct.unpack_from(endian+'I',commands,position+8)[0]
     if nameoffset<12 or nameoffset>=command_size:raise ValueError('MACHO_STRING_OFFSET')
     name=commands[position+nameoffset:position+command_size].split(b'\0',1)[0]
     if len(name)>4096:raise ValueError('MACHO_STRING_CAP')
     imports.append(dict(command=hex(command),name=name.decode('utf-8','strict')))
    position+=command_size
   output.append(dict(cpu=actual_cpu,subtype=actual_sub,offset=offset,bytes=length,filetype=filetype,imports=imports))
  digest=hashlib.sha256();count=0
  while True:
   data=os.pread(fd,65536,count)
   if not data:break
   count+=len(data);digest.update(data)
  after=os.fstat(fd)
  if count!=size or (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns):raise ValueError('MACHO_CHANGED')
  return dict(path=str(path),device=before.st_dev,inode=before.st_ino,bytes=size,sha256=digest.hexdigest(),slices=output,loadedOrExecuted=False)
 finally:os.close(fd)
