'use strict'
const LIMIT = 128 * 1024
const CHILD = "setTimeout(() => process.exit(78), 1000).unref(); process.stdout.write('PMG-STDIO-OK\\n')"
function nativeError(error) {
  const scalar = name => ['string', 'number'].includes(typeof error?.[name]) ? String(error[name]).slice(0, 256) : null
  return {name: scalar('name'), message: scalar('message'), code: scalar('code'), errno: scalar('errno'),
    syscall: scalar('syscall'), path: scalar('path'),
    spawnargs: Array.isArray(error?.spawnargs) ? error.spawnargs.slice(0, 8).map(v => String(v).slice(0, 256)) : null,
    ownProperties: error ? Object.getOwnPropertyNames(error).slice(0, 16).map(v=>v.slice(0,256)) : []}
}
function start({spawn, clock, record, executable, cwd, env}) {
  const state = {phase:'S50-spawn-start', error:null, spawned:false, exit:null, close:null, bytes:0, stdout:'', hold:false}
  let child, timer
  const save = (step, details={}) => {
    try { if (record({step, ...details}) !== true) throw Error('recorder did not confirm') }
    catch (e) { state.hold=true; state.persistenceUnknown=true }
  }
  const finish = () => {
    state.success = !state.hold && state.spawned && state.exit?.code===0 && state.close?.code===0 &&
      state.exit.signal===null && state.close.signal===null && state.stdout==='PMG-STDIO-OK\n' && !state.error
    save('S70-observed-terminal', {state})
    if (state.persistenceUnknown) state.success=false
    if (timer !== undefined) clock.clear(timer)
  }
  save('S50-spawn-start', {argv:[executable,'-e',CHILD]})
  if (state.hold) return state
  try {
    child=spawn(executable, ['-e',CHILD], {cwd,env,stdio:['ignore','pipe','pipe'],shell:false,detached:false})
  } catch (error) {
    state.error=nativeError(error);state.hold=true
    save('S60-spawn-throw',{error:state.error});finish();return state
  }
  // Register every settlement listener before any asynchronous wait.
  child.once('error', error => {state.error=nativeError(error);state.hold=true;save('S60-native-error',{error:state.error})})
  child.once('exit', (code,signal) => {state.exit={code,signal};save('S61-exit',{exit:state.exit})})
  child.once('close', (code,signal) => {state.close={code,signal};save('S62-close',{close:state.close});finish()})
  child.once('spawn', () => {state.spawned=true;save('S51-spawn-observed',{pid:child.pid,spawnfile:child.spawnfile,spawnargs:child.spawnargs})})
  const stream = (which, data) => {
    state.bytes+=data.length
    if (state.bytes>LIMIT) {state.hold=true;save('S63-stream-cap',{seen:state.bytes});return}
    if(which==='stdout') state.stdout=(state.stdout+data.toString('utf8')).slice(0,1024)
    else if(data.length) state.hold=true
    save('S64-stream',{which,bytes:data.length,text:data.toString('utf8').slice(0,1024)})
  }
  child.stdout?.on('data', data => stream('stdout',data))
  child.stderr?.on('data', data => stream('stderr',data))
  timer=clock.set(() => {state.hold=true;save('S65-observation-timeout',{exit:state.exit,close:state.close})}, 3500)
  return state
}
module.exports={start,nativeError,CHILD}
