'use strict'
// Construction is injected; this module never imports or creates a native Worker.
function prepare({makeWorker,emit,clock,filename,env}){
  const state={created:false,go:false,online:false,message:false,exit:null,error:null,terminated:false,unknown:false}
  let worker,timer,guard
  const record=value=>{try{if(emit(value)!==true)throw Error('unconfirmed recorder')}catch{state.unknown=true}}
  const fields=error=>Object.fromEntries(['name','message','code','errno','syscall','path'].map(k=>[k,['string','number'].includes(typeof error?.[k])?String(error[k]).slice(0,256):null]))
  record({step:'W05-await-durable-go'})
  function go(value){
    if(state.go||value!=='GO\n'||state.unknown){state.unknown=true;record({step:'W06-invalid-or-repeated-go',hold:true});return false}
    state.go=true;record({step:'W10-before-Worker',filename})
    if(state.unknown)return false
    try{worker=makeWorker(filename,{name:'orca-journal-sql-writer',execArgv:[],env,workerData:{probe:'source-free-only'},stdout:true,stderr:true,resourceLimits:{codeRangeSizeMb:64,maxYoungGenerationSizeMb:8}});state.created=true}
    catch(error){state.error=fields(error);record({step:'W11-constructor-error',error:state.error});return false}
    const createdThreadId=worker.threadId
    worker.once('error',error=>{state.error=fields(error);record({step:'W60-error',error:state.error,createdThreadId})})
    worker.once('messageerror',error=>{state.error=fields(error);record({step:'W61-message-error',error:state.error,createdThreadId})})
    worker.once('online',()=>{state.online=true;record({step:'W20-online',createdThreadId,scope:'thread id is not OS PID'})})
    worker.once('message',value=>{state.message=value==='PMG-WORKER-OK';if(!state.message)state.unknown=true;record({step:'W30-message',matched:state.message,createdThreadId})})
    worker.once('exit',code=>{state.exit=code;clock.clear(timer);clock.clear(guard);record({step:'W70-exit',code,createdThreadId,success:code===0&&state.online&&state.message&&!state.error&&!state.unknown&&!state.terminated})})
    for(const [name,stream] of [['stdout',worker.stdout],['stderr',worker.stderr]])stream?.on('data',data=>{state.unknown=true;record({step:'W62-unexpected-stream',name,bytes:data.length})})
    for(const [name,stream] of [['stdout',worker.stdout],['stderr',worker.stderr]])stream?.once('error',error=>{state.unknown=true;record({step:'W63-stream-error',name,error:fields(error),createdThreadId})})
    timer=clock.set(()=>{if(state.exit!==null)return;state.terminated=true;record({step:'W80-owned-handle-terminate',createdThreadId});try{Promise.resolve(worker.terminate()).then(code=>record({step:'W81-terminate-return',code}),error=>{state.unknown=true;record({step:'W82-terminate-unknown',error:fields(error)})})}catch(error){state.unknown=true;record({step:'W82-terminate-unknown',error:fields(error)})}},3000)
    return true
  }
  guard=clock.set(()=>{state.unknown=true;record({step:'W90-observation-deadline',hold:true})},8000)
  return {state,go}
}
module.exports={prepare}
