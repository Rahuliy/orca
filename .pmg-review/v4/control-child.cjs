const { spawn } = require('node:child_process')
const mode = process.argv[2]
const allowed = ['normal', 'nonzero', 'timeout', 'cancel', 'injected-eperm', 'actual-eperm', 'detached', 'flood', 'fault', 'descendant']
if (!allowed.includes(mode)) process.exit(78)
console.log(JSON.stringify({ kind: 'control-start', pid: process.pid, ppid: process.ppid, mode }))
console.error('source-free-control-stderr')
const safeExit = setTimeout(() => process.exit(0), mode === 'descendant' ? 1800 : 3500)
if (mode === 'normal' || mode === 'nonzero') {
  setTimeout(() => process.exit(mode === 'normal' ? 0 : 7), 120)
} else if (mode === 'detached') {
  const descendant = spawn(process.execPath, [__filename, 'descendant'], {
    detached: true,
    stdio: ['ignore', 'ignore', 'ignore'],
    env: { ...process.env }
  })
  console.log(JSON.stringify({ kind: 'detached-control', pid: descendant.pid, parent: process.pid }))
  descendant.unref()
  setTimeout(() => process.exit(0), 700)
} else if (mode === 'flood') {
  const block = Buffer.alloc(16384, 88)
  let remaining = 128
  const write = () => {
    while (remaining-- > 0) {
      if (!process.stdout.write(block)) {
        process.stdout.once('drain', write)
        return
      }
    }
  }
  write()
}
