'use strict'
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),vm=require('node:vm')
const verifiedObjects=new WeakSet()
const sha=data=>crypto.createHash('sha256').update(data).digest('hex')
function boundedFile(filename,cap){
 const fd=fs.openSync(filename,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW)
 try{
  const before=fs.fstatSync(fd);if(!before.isFile()||before.size>cap)throw Error('input type/size')
  const data=fs.readFileSync(fd),after=fs.fstatSync(fd),current=fs.lstatSync(filename)
  if(data.length!==before.size||!current.isFile()||before.dev!==current.dev||before.ino!==current.ino||before.size!==after.size||before.mtimeMs!==after.mtimeMs)throw Error('input changed')
  return data
 }finally{fs.closeSync(fd)}
}
function verify({expectedConfigSHA256,read=boundedFile,runtimePath=process.execPath}={}){
 const raw=read(path.join(__dirname,'WORKER-CONFIG.json'),32768)
 if(typeof expectedConfigSHA256!=='string'||sha(raw)!==expectedConfigSHA256)throw Error('reviewed config binding required')
 const config=JSON.parse(raw),child=path.join(__dirname,'worker-child.cjs'),entry=path.join(__dirname,'worker-entry.cjs')
 if(config.id!=='pmg-file-worker-v17'||config.childPath!==child||JSON.stringify(config.argv)!==JSON.stringify(['/usr/bin/sandbox-exec','-f',config.profile,'/usr/local/bin/node',entry]))throw Error('literal Worker command/path binding')
 if(fs.realpathSync(runtimePath)!==config.runtime.realPath)throw Error('runtime path mismatch')
 const runtimeFD=fs.openSync(config.runtime.realPath,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW)
 try{
  const before=fs.fstatSync(runtimeFD),hasher=crypto.createHash('sha256'),buffer=Buffer.alloc(65536);let count=0,n
  if(!before.isFile()||before.dev!==config.runtime.device||before.ino!==config.runtime.inode||before.size!==config.runtime.bytes)throw Error('runtime identity mismatch')
  while((n=fs.readSync(runtimeFD,buffer,0,buffer.length,null))>0){count+=n;if(count>before.size)throw Error('runtime grew');hasher.update(buffer.subarray(0,n))}
  const after=fs.fstatSync(runtimeFD)
  if(count!==before.size||before.mtimeMs!==after.mtimeMs||hasher.digest('hex')!==config.runtime.sha256)throw Error('runtime content mismatch')
 }finally{fs.closeSync(runtimeFD)}
 const snapshots={}
 for(const [filename,pin] of Object.entries(config.sourcePins)){
  const data=read(filename,65536);if(sha(data)!==pin)throw Error('Worker source/profile identity mismatch')
  snapshots[filename]=data
 }
 for(const name of ['worker-core.cjs','worker-child.cjs','worker-entry.cjs'])if(!snapshots[path.join(__dirname,name)])throw Error('incomplete Worker graph')
 const verified={config,snapshots,configSHA256:sha(raw)};verifiedObjects.add(verified);return verified
}
function start({verified,makeWorker,input,output,clock,finish}){
 if(!verifiedObjects.has(verified))throw Error('verified input graph required before helper execution')
 const module={exports:{}}
 vm.runInThisContext('(function(module,exports){'+verified.snapshots[path.join(__dirname,'worker-core.cjs')].toString('utf8')+'\n})',{filename:path.join(__dirname,'worker-core.cjs')})(module,module.exports)
 let core,buffer='',inputBytes=0,seen=0,events=0,closed=false
 const emit=event=>{
  if(event.step==='W05-await-durable-go')event={...event,configSHA256:verified.configSHA256,childPath:verified.config.childPath}
  const line=JSON.stringify(event)+'\n';seen+=Buffer.byteLength(line);events++
  if(Buffer.byteLength(line)>4096||seen>32768||events>20)return false
  try{return output.write(line)===true}catch{if(core)core.state.unknown=true;finish(1);return false}
 }
 const hold=reason=>{if(core)core.state.unknown=true;emit({step:'W06-input-HOLD',reason});finish(1)}
 output.on?.('error',()=>{if(core)core.state.unknown=true;finish(1)})
 input.on('error',error=>hold({name:error.name,code:error.code??null,errno:error.errno??null,syscall:error.syscall??null,path:error.path??null}))
 input.on('end',()=>{closed=true;if(buffer||!core?.state.go)hold('EOF before exact complete GO')})
 input.on('close',()=>{if(!closed&&!core?.state.go)hold('input closed before GO')})
 input.on('data',value=>{
  inputBytes+=Buffer.byteLength(value)
  if(inputBytes>16){hold('GO input ceiling');return}
  buffer+=Buffer.isBuffer(value)?value.toString('utf8'):String(value)
  while(buffer.includes('\n')){
   const at=buffer.indexOf('\n'),line=buffer.slice(0,at+1);buffer=buffer.slice(at+1)
   if(!core||!core.go(line))hold('malformed/repeated/unconfirmed GO')
  }
 })
 core=module.exports.prepare({makeWorker,emit,clock,filename:verified.config.childPath,env:verified.config.environment})
 return {core,stats:()=>({seen,events,inputBytes})}
}
function nativeAdapters(){
 return {makeWorker:(filename,options)=>{const {Worker}=require('node:worker_threads');return new Worker(filename,options)},input:process.stdin,output:process.stdout,clock:{set:(fn,ms)=>setTimeout(fn,ms),clear:timer=>clearTimeout(timer)},finish:code=>{process.exitCode=code}}
}
function release(read=boundedFile){
 const raw=read(path.join(__dirname,'worker-execution-selection.json'),8192),gate=JSON.parse(raw)
 if(gate.reviewApproved!==true||gate.executionSelected!==true||typeof gate.reviewer!=='string'||!gate.reviewer||gate.reviewer==='orca_session_id:fa84f56a-7c87-4873-b2b4-14a9510c3d24'||!gate.selectionRef||gate.selectionRef==='msg_ebe1cf8ddf5b'||!gate.invocationId||typeof gate.configSHA256!=='string')throw Error('separate independent review and execution selection required')
 return gate
}
if(require.main===module){
 try{const gate=release(),verified=verify({expectedConfigSHA256:gate.configSHA256});start({verified,...nativeAdapters()})}
 catch{process.stderr.write('inactive or mismatched Worker review/execution/input gate; no launch\n');process.exitCode=79}
}
module.exports={verify,start,nativeAdapters,boundedFile,release}
