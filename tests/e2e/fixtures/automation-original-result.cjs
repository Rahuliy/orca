const { execFileSync } = require('node:child_process')
const fs = require('node:fs')
const path = require('node:path')
const { pathToFileURL } = require('node:url')

const [cli, gate] = process.argv.slice(2)
function call(args) {
  const reply = JSON.parse(
    execFileSync(process.execPath, [cli, 'automations', 'receipt', ...args, '--json'], {
      encoding: 'utf8',
      env: process.env,
      timeout: 30_000
    })
  )
  if (!reply.ok) {
    throw new Error('Isolated receipt command failed')
  }
  return reply.result
}
const context = call(['--context'])
if (!path.isAbsolute(context.launchDirectory)) {
  throw new Error('Missing native launch root')
}
const original = path.join(context.launchDirectory, `original-${context.binding.runId}.json`)
const receipt = {
  schemaVersion: 1,
  receiptId: `fixture-${context.binding.runId}`,
  jobKey: 'isolated-local-completion',
  kind: 'completion',
  outcome: 'no-work',
  completedAt: Date.now(),
  summary: 'Explicit isolated completion; no external work.',
  openWork: [],
  sources: [],
  evidence: [{ uri: pathToFileURL(original).href }],
  artifacts: [],
  recovery: pathToFileURL(original).href
}
const fd = fs.openSync(original, 'wx')
try {
  fs.writeFileSync(fd, JSON.stringify({ schemaVersion: 1, binding: context.binding, receipt }))
  fs.fsyncSync(fd)
} finally {
  fs.closeSync(fd)
}
const acknowledgement = call(['--file', original])
fs.writeFileSync(`${gate}.registered`, JSON.stringify(acknowledgement))
const deadline = Date.now() + 90_000
while (!fs.existsSync(gate)) {
  if (Date.now() > deadline) {
    throw new Error('Isolated final-turn barrier expired')
  }
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 25)
}
