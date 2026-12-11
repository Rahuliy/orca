'use strict'
// Inactive proposal only; no actual invocation or thread construction is selected.
const {Worker}=require('node:worker_threads')
const path=require('node:path')
function run(){
  let count=0,bytes=0,worker,exited=false,received=false,fault=null,terminating=false
  const emit=value=>{
    const line=JSON.stringify(value)+'\n'
    if(++count>20 || Buffer.byteLength(line)>2048 || (bytes+=Buffer.byteLength(line))>32768){process.exit(79);return}
    process.stdout.write(line)
  }
  const fields=error=>{
    const scalar=name=>typeof error?.[name]==='string'||typeof error?.[name]==='number'?String(error[name]).slice(0,256):null
    return {name:scalar('name'),message:scalar('message'),code:scalar('code'),errno:scalar('errno'),syscall:scalar('syscall'),path:scalar('path')}
  }
  const absolute=path.join(__dirname,'inactive-worker-child.cjs')
  const guard=setTimeout(()=>{emit({step:'W90-parent-deadline',hold:true,threadExited:exited});process.exit(79)},8000)
  let retire
  emit({step:'W10-before-Worker',filename:absolute,execArgv:[],resourceLimits:{codeRangeSizeMb:64,maxYoungGenerationSizeMb:8}})
  try{
    worker=new Worker(absolute,{name:'orca-journal-sql-writer',execArgv:[],workerData:{probe:'source-free-only'},stdout:true,stderr:true,resourceLimits:{codeRangeSizeMb:64,maxYoungGenerationSizeMb:8}})
  }catch(error){clearTimeout(guard);emit({step:'W11-constructor-error',error:fields(error),hold:true});process.exitCode=1;return}
  const createdThreadId=worker.threadId
  worker.once('error',error=>{fault=fields(error);emit({step:'W60-error',error:fault,createdThreadId})})
  worker.once('messageerror',error=>{fault=fields(error);emit({step:'W61-message-error',error:fault,createdThreadId})})
  worker.once('online',()=>emit({step:'W20-online',createdThreadId,pid:process.pid,identityScope:'thread id is not an OS child PID'}))
  worker.once('message',value=>{received=value==='PMG-WORKER-OK';if(!received)fault={message:'unexpected fixed worker token'};emit({step:'W30-message',matched:received,createdThreadId})})
  worker.once('exit',code=>{
    exited=true;clearTimeout(retire);clearTimeout(guard)
    const success=code===0 && received && fault===null && !terminating
    emit({step:'W70-exit',code,received,error:fault,success,createdThreadId,currentThreadId:worker.threadId})
    process.exitCode=success?0:1
  })
  for(const [name,stream] of [['stdout',worker.stdout],['stderr',worker.stderr]]){
    stream.on('data',data=>{fault={message:'unexpected child stream bytes'};emit({step:'W62-child-stream',name,bytes:data.length,createdThreadId})})
  }
  retire=setTimeout(()=>{
    if(exited)return
    terminating=true;emit({step:'W80-owned-handle-terminate',createdThreadId,currentThreadId:worker.threadId})
    worker.terminate().then(code=>emit({step:'W81-terminate-return',code,createdThreadId}),error=>emit({step:'W82-terminate-unknown',error:fields(error),createdThreadId,hold:true}))
  },3000)
}
if(require.main===module)run()
module.exports={run}
