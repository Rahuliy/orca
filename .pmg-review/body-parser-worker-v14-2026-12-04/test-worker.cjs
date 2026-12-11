'use strict'
const assert=require('node:assert/strict'),{EventEmitter}=require('node:events'),{prepare}=require('./worker-entry.cjs')
const cases=[]
function fixture({ctorError,emitFail}={}){
 const records=[],timers=[];let calls=0,terminated=0
 const worker=new EventEmitter();worker.threadId=7;worker.stdout=new EventEmitter();worker.stderr=new EventEmitter();worker.terminate=()=>{terminated++;return Promise.resolve(1)}
 const core=prepare({makeWorker:(filename,options)=>{calls++;assert(filename.endsWith('/worker-child.cjs'));assert.deepEqual(options.execArgv,[]);if(ctorError)throw ctorError;return worker},emit:value=>{records.push(value);return !emitFail?.(value)},clock:{set:(fn,ms)=>{timers.push({fn,ms});return timers.length},clear:()=>{}}})
 return {core,worker,records,timers,calls:()=>calls,terminated:()=>terminated}
}
function check(name,fn){fn();cases.push({name,passed:true})}
check('no Worker before exact single GO',()=>{const f=fixture();assert.equal(f.calls(),0);f.core.go('GO\n');assert.equal(f.calls(),1);f.core.go('GO\n');assert.equal(f.calls(),1);assert(f.core.state.unknown)})
check('fake owned Worker online/message/exit success with distinct thread identity',()=>{const f=fixture();f.core.go('GO\n');f.worker.emit('online');f.worker.emit('message','PMG-WORKER-OK');f.worker.emit('exit',0);assert.equal(f.records.at(-1).success,true);assert.equal(f.records.at(-1).createdThreadId,7)})
check('invalid or failed pre-GO recorder creates no Worker',()=>{const a=fixture();a.core.go('invalid');assert.equal(a.calls(),0);const b=fixture({emitFail:v=>v.step==='W05-await-durable-go'});b.core.go('GO\n');assert.equal(b.calls(),0)})
check('constructor native fields retained without syscall guess',()=>{const f=fixture({ctorError:Object.assign(Error('EPERM'),{code:'EPERM',errno:-1})});f.core.go('GO\n');assert.equal(f.core.state.error.errno,'-1');assert.equal(f.core.state.error.syscall,null)})
check('early Worker error and negative/late token cannot pass',()=>{const f=fixture();f.core.go('GO\n');f.worker.emit('error',Object.assign(Error('denied'),{code:'EPERM'}));f.worker.emit('exit',1);f.worker.emit('message','PMG-WORKER-OK');assert.equal(f.records.find(v=>v.step==='W70-exit').success,false)})
check('unexpected message or child stream holds',()=>{const f=fixture();f.core.go('GO\n');f.worker.emit('online');f.worker.emit('message','wrong');f.worker.stdout.emit('data',Buffer.from('unexpected'));f.worker.emit('exit',0);assert.equal(f.records.at(-1).success,false)})
check('deadline records unknown and handle retirement calls only created object',()=>{const f=fixture();f.core.go('GO\n');f.timers.find(t=>t.ms===3000).fn();assert.equal(f.terminated(),1);f.timers.find(t=>t.ms===8000).fn();assert.equal(f.core.state.unknown,true)})
check('synchronous original Worker-handle retirement failure stays unknown',()=>{const f=fixture();f.worker.terminate=()=>{throw Object.assign(Error('denied'),{code:'EPERM'})};f.core.go('GO\n');f.timers.find(t=>t.ms===3000).fn();assert(f.core.state.unknown);assert.equal(f.records.at(-1).error.code,'EPERM')})
;(async()=>{const f=fixture();f.worker.terminate=()=>Promise.reject(Object.assign(Error('denied'),{code:'EPERM'}));f.core.go('GO\n');f.timers.find(t=>t.ms===3000).fn();await Promise.resolve();assert(f.core.state.unknown);cases.push({name:'owned Worker-handle retirement denial stays unknown',passed:true});console.log(JSON.stringify({cases,count:cases.length,scope:'Injected fake Worker/EventEmitter/clock/record only; nativeFactory never called, no worker_threads module loaded, no process spawn/IPC/thread.'}))})().catch(error=>{console.error(error);process.exitCode=1})
