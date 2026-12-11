const fs = require('node:fs')
const path = require('node:path')
const crypto = require('node:crypto')
const { spawn } = require('node:child_process')
const cwd = process.cwd()
const output = path.join(cwd, '.pmg-review/v3/resolution-only-2')
const cache = '/Users/rahuliyer/Library/pnpm/store/v11/links/'
const config = path.join(cwd, '.pmg-review/v3/tsconfig.resolve-only-2.json')
const tools = JSON.parse(fs.readFileSync(path.join(cwd, '.pmg-review/paths.json'), 'utf8'))
const compiler = path.join(tools.typescript, 'bin/tsc')
const hash = (bytes) => crypto.createHash('sha256').update(bytes).digest('hex')
let written = 0
const save = (name, value) => {
  const bytes = Buffer.from(typeof value === 'string' ? value : JSON.stringify(value, null, 2))
  if (bytes.length > 8 * 1024 * 1024 || written + bytes.length > 16 * 1024 * 1024) throw new Error('resolver report cap')
  fs.writeFileSync(path.join(output, name), bytes, { flag: 'wx', mode: 0o600 })
  written += bytes.length
}
fs.mkdirSync(output, { mode: 0o700 })
const argv = [compiler, '--project', config, '--pretty', 'false', '--listFilesOnly', '--traceResolution']
save('invocation.json', { argv: ['/usr/local/bin/node', ...argv], configSHA256: hash(fs.readFileSync(config)), compilerSHA256: hash(fs.readFileSync(compiler)), noSemanticCheck: true })
const child = spawn('/usr/local/bin/node', argv, { cwd, env: process.env, stdio: ['ignore', 'pipe', 'pipe'] })
save('spawn.json', { pid: child.pid, parentPid: process.pid, commandSHA256: hash(Buffer.from(JSON.stringify(argv))), authority: 'launcher observation only; controller persists native incarnation before signalling' })
let first = Buffer.alloc(0)
let tail = Buffer.alloc(0)
let pending = ''
let seen = 0
let parserError = null
const files = new Set()
const metadata = new Set()
const missing = new Map()
const successful = new Set()
const parseLine = (line) => {
  const trimmed = line.trim()
  if (trimmed.startsWith('/') && /\.(?:[cm]?ts|tsx|[cm]?js|json)$/.test(trimmed)) files.add(trimmed)
  let match = line.match(/Module name '([^']+)' was not resolved/)
  if (match) missing.set(match[1], (missing.get(match[1]) || 0) + 1)
  match = line.match(/Type reference directive '([^']+)' was not resolved/)
  if (match) missing.set(`types:${match[1]}`, (missing.get(`types:${match[1]}`) || 0) + 1)
  match = line.match(/successfully resolved to '([^']+)'/)
  if (match) successful.add(match[1])
  for (const value of line.matchAll(/'([^']*package\.json)'/g)) metadata.add(value[1])
}
const consume = (chunk) => {
  seen += chunk.length
  if (first.length < 65536) first = Buffer.concat([first, chunk]).subarray(0, 65536)
  tail = Buffer.concat([tail, chunk]).subarray(-131072)
  pending += chunk.toString('utf8')
  if (pending.length > 1048576) { parserError = 'line accumulator cap'; pending = ''; return }
  let split
  while ((split = pending.indexOf('\n')) !== -1) {
    parseLine(pending.slice(0, split))
    pending = pending.slice(split + 1)
  }
}
child.stdout.on('data', consume)
child.stderr.on('data', consume)
child.on('error', (error) => { parserError = error.code || 'spawn error' })
child.on('close', (code, signal) => {
  if (pending) parseLine(pending)
  const pins = {}
  const outside = []
  const unreadable = []
  for (const name of new Set([...files, ...successful, ...metadata, config, compiler])) {
    try {
      if (!fs.existsSync(name) || !fs.statSync(name).isFile()) continue
      const real = fs.realpathSync(name)
      if (!(real.startsWith(cwd + '/') || real.startsWith(cache))) { outside.push(real); continue }
      pins[real] = hash(fs.readFileSync(real))
    } catch (error) { unreadable.push({ name, code: error.code || 'unknown' }) }
  }
  try {
    save('trace-prefix.txt', first.toString('utf8'))
    save('trace-suffix.txt', tail.toString('utf8'))
    save('read-inputs.json', pins)
    save('file-list.json', [...files])
    save('result.json', { exit: code, signal, parserError, rawTraceBytes: seen, rawTraceRetainedBytes: first.length + tail.length,
      missingResolutionBranches: Object.fromEntries(missing), sourceFileCount: files.size, successfulResolutionCount: successful.size,
      outsideAllowedRoots: outside, unreadableInputs: unreadable, semanticAttempt: false,
      limit: 'Resolution-only inspection; not type checking, and missing branches prevent a complete closure claim.' })
    console.log(JSON.stringify({ exit: code, signal, files: files.size, missing: missing.size, outside: outside.length, parserError }))
  } catch (error) {
    console.error(JSON.stringify({ reportError: error.code || error.message, exit: code, signal }))
    process.exitCode = 1
  }
})
