const fs = require('node:fs')
const cp = require('node:child_process')
const net = require('node:net')
const { Worker } = require('node:worker_threads')
const path = require('node:path')
const scratch = __dirname
const positive = path.join(scratch, 'boundary-state', 'owned-write.bin')
const negative = path.join(scratch, 'boundary-state', 'foreign-write.bin')
const newNegative = path.join(scratch, 'boundary-state', 'unlisted-create.bin')
const guard = setTimeout(() => process.exit(79), 3000)
if (process.argv[2] === 'ipc-child') {
  process.on('message', value => { if (value === 'source-free-ping') { clearTimeout(guard); process.send('source-free-pong'); process.disconnect() } })
} else {
  ;(async () => {
    const evidence = {}
    const fd = fs.openSync(positive, 'wx', 0o600)
    try { fs.writeSync(fd, Buffer.from('source-free-owned-write')); fs.fsyncSync(fd) } finally { fs.closeSync(fd) }
    evidence.positiveOwnedWrite = true
    for (const [name, file] of [['foreignOverwrite', negative], ['unlistedCreate', newNegative]]) {
      try { fs.writeFileSync(file, 'forbidden'); throw new Error('foreign write unexpectedly permitted') }
      catch (error) { if (!['EPERM', 'EACCES'].includes(error.code)) throw error; evidence[name] = error.code }
    }
    const forbidden = cp.spawnSync('/usr/bin/true', [], { stdio: 'ignore' })
    if (!forbidden.error || !['EPERM', 'EACCES'].includes(forbidden.error.code)) throw new Error('unlisted executable was not refused')
    evidence.foreignExecutable = forbidden.error.code
    const ipc = cp.fork(__filename, ['ipc-child'], { stdio: ['ignore', 'ignore', 'ignore', 'ipc'], env: process.env })
    await new Promise((resolve, reject) => {
      ipc.once('error', reject)
      ipc.once('message', value => value === 'source-free-pong' ? resolve() : reject(new Error('wrong IPC response')))
      ipc.send('source-free-ping')
    })
    await new Promise((resolve, reject) => ipc.once('exit', code => code === 0 ? resolve() : reject(new Error('IPC child failed'))))
    evidence.ownedAnonymousIpc = true
    const worker = new Worker('require("node:worker_threads").parentPort.postMessage("source-free-worker")', { eval: true })
    await new Promise((resolve, reject) => { worker.once('error', reject); worker.once('message', value => value === 'source-free-worker' ? resolve() : reject(new Error('worker reply mismatch'))) })
    await new Promise(resolve => worker.once('exit', resolve))
    evidence.ownedWorkerThread = true
    await new Promise((resolve, reject) => {
      const server = net.createServer()
      server.once('error', error => ['EPERM', 'EACCES'].includes(error.code) ? resolve() : reject(error))
      server.listen(path.join(scratch, 'boundary-state', 'unlisted.sock'), () => { server.close(); reject(new Error('unlisted Unix socket was permitted')) })
    })
    evidence.unlistedUnixIpcDenied = true
    clearTimeout(guard)
    console.log(JSON.stringify(evidence))
  })().catch(error => { console.log(JSON.stringify({ hold: true, error: String(error.message).slice(0, 512) })); clearTimeout(guard); process.exitCode = 1 })
}
