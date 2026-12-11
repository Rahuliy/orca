'use strict'
// Inactive source-free file-worker proposal; never imported or executed in this stage.
const {parentPort}=require('node:worker_threads')
if(!parentPort)throw Error('owned worker port required')
setTimeout(()=>process.exit(79),1000).unref()
parentPort.postMessage('PMG-WORKER-OK')
parentPort.close()
