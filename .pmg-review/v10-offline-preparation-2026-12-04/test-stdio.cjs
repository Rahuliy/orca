'use strict'
const assert=require('node:assert/strict')
const {EventEmitter}=require('node:events')
const {start}=require('./stdio-step.cjs')
const cases=[]
function fixture({throwError,failRecord}={}) {
  const child=new EventEmitter();child.pid=123;child.stdout=new EventEmitter();child.stderr=new EventEmitter()
  const records=[];let timer,spawns=0,clears=0
  const state=start({spawn:()=>{spawns++;if(throwError)throw throwError;return child},
    clock:{set:cb=>{timer=cb;return 1},clear:()=>clears++},record:r=>{records.push(structuredClone(r));return !failRecord?.(r)},
    executable:'/fixed/node',cwd:'/owned',env:{HOME:'/owned'}})
  return {child,state,records,timeout:()=>timer(),spawns:()=>spawns,clears:()=>clears}
}
function check(name,fn){fn();cases.push({name,passed:true})}
check('early native error followed by close retains errno and missing exit',()=>{
 const f=fixture();const e=Object.assign(Error('spawn EPERM'),{code:'EPERM',errno:-1,syscall:'spawn /fixed/node',path:'/fixed/node',spawnargs:['-e','fixed']})
 f.child.emit('error',e);f.child.emit('close',-1,null)
 assert.equal(f.state.error.code,'EPERM');assert.equal(f.state.error.errno,'-1');assert.equal(f.state.exit,null);assert.equal(f.state.success,false)
 assert.deepEqual(f.records.map(r=>r.step),['S50-spawn-start','S60-native-error','S62-close','S70-observed-terminal'])
})
check('normal spawn streams exit close and single launch',()=>{const f=fixture();f.child.emit('spawn');f.child.stdout.emit('data',Buffer.from('PMG-STDIO-OK\n'));f.child.emit('exit',0,null);f.child.emit('close',0,null);assert.equal(f.state.success,true);assert.equal(f.spawns(),1);assert.equal(f.clears(),1)})
check('synchronous exception preserved',()=>{const f=fixture({throwError:Object.assign(Error('failure'),{code:'EACCES',errno:13})});assert.equal(f.state.error.code,'EACCES');assert.equal(f.state.success,false)})
check('initial journal refusal prevents spawn',()=>{const f=fixture({failRecord:r=>r.step==='S50-spawn-start'});assert.equal(f.spawns(),0);assert.equal(f.state.persistenceUnknown,true)})
check('later persistence failure does not erase actual exit',()=>{const f=fixture({failRecord:r=>r.step==='S61-exit'});f.child.emit('spawn');f.child.emit('exit',3,null);f.child.emit('close',3,null);assert.equal(f.state.exit.code,3);assert.equal(f.state.success,false);assert.equal(f.state.persistenceUnknown,true)})
check('timeout is explicit unknown with no process signal',()=>{const f=fixture();f.timeout();assert.equal(f.state.hold,true);assert.equal(f.state.exit,null);assert.equal(f.records.at(-1).step,'S65-observation-timeout')})
check('stream overflow and negative exit cannot succeed',()=>{const f=fixture();f.child.emit('spawn');f.child.stdout.emit('data',Buffer.alloc(131073));f.child.emit('exit',1,null);f.child.emit('close',1,null);assert.equal(f.state.hold,true);assert.equal(f.state.stdout,'');assert.equal(f.state.success,false)})
check('terminal recorder refusal revokes apparent success',()=>{const f=fixture({failRecord:r=>r.step==='S70-observed-terminal'});f.child.emit('spawn');f.child.stdout.emit('data',Buffer.from('PMG-STDIO-OK\n'));f.child.emit('exit',0,null);f.child.emit('close',0,null);assert.equal(f.state.success,false)})
console.log(JSON.stringify({scope:'fake EventEmitter spawn/clock/record; no real child, signals, IPC or threads',cases}))
