'use strict'
// The actual CLI is unavailable in this source/synthetic stage.
if(require.main===module){process.stderr.write('inactive Worker composition; no native execution selected\n');process.exitCode=79}
function nativeFactory(filename,options){const {Worker}=require('node:worker_threads');return new Worker(filename,options)}
function prepare({makeWorker,emit,clock}){
  const config=require('./WORKER-CONFIG.json')
  const fixed=require('node:path').join(__dirname,'worker-child.cjs')
  if(config.id!=='pmg-file-worker-v14'||config.childPath!==fixed)throw Error('fixed Worker child required')
  return require('./worker-core.cjs').prepare({makeWorker,emit,clock,filename:fixed,env:config.environment})
}
module.exports={prepare,nativeFactory}
