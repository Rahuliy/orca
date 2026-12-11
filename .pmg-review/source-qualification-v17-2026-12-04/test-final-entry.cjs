'use strict'
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict'),{EventEmitter}=require('node:events'),entry=require('./worker-entry.cjs')
const hash=v=>crypto.createHash('sha256').update(v).digest('hex'),binding=hash(fs.readFileSync(path.join(__dirname,'WORKER-CONFIG.json'))),verified=entry.verify({expectedConfigSHA256:binding}),records=[],input=new EventEmitter(),output=new EventEmitter(),worker=new EventEmitter(),timers=[]
let constructed=0
worker.threadId=17;worker.stdout=new EventEmitter();worker.stderr=new EventEmitter();worker.terminate=()=>Promise.resolve(1)
output.write=line=>{records.push(JSON.parse(line));return true}
const state=entry.start({verified,input,output,makeWorker:(file,options)=>{assert.equal(file,verified.config.childPath);constructed++;return worker},clock:{set:(fn,ms)=>{timers.push({fn,ms});return fn},clear:()=>{}},finish:code=>{throw Error('unexpected finish '+code)}})
assert.equal(constructed,0);assert.equal(records[0].configSHA256,binding);input.emit('data','G');assert.equal(constructed,0);input.emit('data','O\n');worker.emit('online');worker.emit('message','PMG-WORKER-OK');worker.emit('exit',0);assert.equal(constructed,1);assert.equal(records.at(-1).success,true)
assert.throws(()=>entry.release());assert.throws(()=>entry.verify({expectedConfigSHA256:'wrong'}));assert.throws(()=>entry.verify({expectedConfigSHA256:binding,runtimePath:'/Library/Developer/CommandLineTools/usr/bin/python3'}))
console.log(JSON.stringify({passed:true,count:4,configSHA256:binding,sourceSHA256:hash(fs.readFileSync(path.join(__dirname,'worker-entry.cjs'))),scope:'Final whole snapshot/config/runtime verify and original fake Worker/GO handle under final binding; no nativeAdapters/Worker/thread execution'}))
