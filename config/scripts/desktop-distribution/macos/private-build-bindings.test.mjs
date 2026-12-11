import { afterEach, describe, expect, it, vi } from 'vitest'
import { mkdtempSync, realpathSync, rmSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { EventEmitter } from 'node:events'
import { PassThrough } from 'node:stream'
import privateBuilder from './private-builder-environment.cjs'
import { localMacBuilderInvocation } from './build-mac-local.mjs'
import { privateMacInputFixture } from './private-mac-input.test-fixture.mjs'
import { runTask } from '../../preflight/changed-checks/check-changed.mjs'
import { buildNativeForPlatform } from '../../native-build/composition/build-native-for-platform.mjs'

const roots = []
const identity = { commit: 'synthetic', version: '1.4.214-local.synthetic' }
const nativeArgs = [
  'config/scripts/native-build/node-addons/ensure-native-runtime.mjs',
  '--runtime=node'
]
const leaves = [
  'config/scripts/native-build/macos/build-computer-macos.mjs',
  'config/scripts/native-build/macos/build-keyboard-layout-macos.mjs',
  'config/scripts/native-build/macos/build-notification-status-macos.mjs',
  'config/scripts/native-build/macos/build-process-footprint-macos.mjs',
  'config/scripts/native-build/macos/build-menu-bar-macos.mjs',
  'config/scripts/native-build/macos/build-socket-owner-macos.mjs'
]
const scripts = [
  'computer',
  'keyboard-layout',
  'notification-status',
  'process-footprint',
  'menu-bar',
  'socket-owner'
].map((s) => `build:${s}-macos`)
const fixture = () => {
  const root = realpathSync(mkdtempSync(join(tmpdir(), 'p117-')))
  roots.push(root)
  const input = privateMacInputFixture(root)
  const env = privateBuilder.createPrivateBuilderEnvironment({
    root: join(root, 'b'),
    pathEntries: ['/usr/bin', '/bin'],
    macBuild: input.macBuild
  })
  return { root, env, ...input }
}
afterEach(() => {
  vi.restoreAllMocks()
  vi.useRealTimers()
  for (const root of roots.splice(0)) {
    rmSync(root, { recursive: true, force: true })
  }
})

describe('three build bindings: private Mac launcher', () => {
  it('selects exactly one dir/arm64 unpacked input and preserves ordinary argv/environment', () => {
    const { root, env, dist } = fixture()
    expect(localMacBuilderInvocation(env, identity, { root })).toEqual({
      program: process.execPath,
      args: [
        join(root, 'node_modules/electron-builder/cli.js'),
        '--config',
        'config/electron-builder.config.cjs',
        '--mac',
        '--dir',
        '--arm64',
        '--publish',
        'never',
        `-c.directories.output=${env.ORCA_PRIVATE_BUILD_OUTPUT}`,
        `-c.electronDist=${dist}`
      ],
      environment: {
        ...env,
        ORCA_BUILD_COMMIT: identity.commit,
        ORCA_LOCAL_BUILD_VERSION: identity.version
      }
    })
    expect(localMacBuilderInvocation({ ORDINARY: 'synthetic' }, identity)).toEqual({
      program: process.platform === 'win32' ? 'pnpm.cmd' : 'pnpm',
      args: ['exec', 'electron-builder', '--config', 'config/electron-builder.config.cjs', '--mac'],
      environment: {
        ORDINARY: 'synthetic',
        ORCA_BUILD_COMMIT: identity.commit,
        ORCA_LOCAL_BUILD_VERSION: identity.version
      }
    })
  })
  it.each([
    undefined,
    null,
    {},
    { target: 'dmg', arch: 'arm64', electronDist: '/foreign' },
    { target: 'dir', arch: 'x64', electronDist: '/foreign' },
    { target: 'dir', arch: 'arm64', electronDist: '/foreign' }
  ])('refuses missing, malformed or alternate selection %#', (macBuild) => {
    const { root, env } = fixture()
    const file = env.ORCA_PRIVATE_BUILD_SELECTION
    writeFileSync(file, JSON.stringify({ ...JSON.parse(readFileSync(file, 'utf8')), macBuild }))
    expect(() => localMacBuilderInvocation(env, identity, { root })).toThrow()
  })
  it.each(['electron-v45.4.1-darwin-arm64.zip', 'electron-v45.4.1-darwin-x64.zip'])(
    'refuses archive ambiguity %s before any invocation',
    (name) => {
      const { root, env, dist } = fixture()
      writeFileSync(join(dist, name), 'synthetic archive')
      expect(() => localMacBuilderInvocation(env, identity, { root })).toThrow(/unpacked/)
    }
  )
  it.each(['linux', 'x64'])('refuses a nonmatching executing host %s', (value) => {
    const { root, env } = fixture()
    const key = value === 'linux' ? 'platform' : 'arch'
    const descriptor = Object.getOwnPropertyDescriptor(process, key)
    try {
      Object.defineProperty(process, key, { ...descriptor, value })
      expect(() => localMacBuilderInvocation(env, identity, { root })).toThrow(
        /matching darwin-arm64/
      )
    } finally {
      Object.defineProperty(process, key, descriptor)
    }
  })
  it.each(['version', 'x64', 'short'])(
    'refuses wrong cached input %s through static bytes only',
    (kind) => {
      const { root, env, dist, executable } = fixture()
      if (kind === 'version') {
        writeFileSync(join(dist, 'version'), '45.4.0')
      } else if (kind === 'short') {
        writeFileSync(executable, 'bad')
      } else {
        const bytes = readFileSync(executable)
        bytes.writeUInt32LE(0x01000007, 4)
        writeFileSync(executable, bytes)
      }
      expect(() => localMacBuilderInvocation(env, identity, { root })).toThrow()
    }
  )
})

describe('three build bindings: native readiness child', () => {
  it('projects only the readiness environment while preserving gate metadata and selection for every other step', async () => {
    const { root, env } = fixture()
    const gateEnv = { ...env, ORCA_CODE_QUALITY_BASE: 'synthetic-base', FORCE_COLOR: '1' }
    const calls = []
    const steps = [
      { program: process.execPath, args: nativeArgs },
      { program: 'synthetic-unit-runner', args: ['exact-selected-test'] }
    ]
    const result = await runTask(
      { name: 'synthetic unit task', steps },
      {
        root,
        env: gateEnv,
        privateEnvironment: env,
        stepTimeoutMs: 1234,
        runProcess: async (spec, mode) => {
          calls.push({ spec, mode })
          return { code: 0, stdout: '', stderr: '' }
        }
      }
    )
    expect(result.ok).toBe(true)
    expect(calls).toEqual(
      steps.map((step, i) => ({
        spec: { ...step, cwd: root, env: i === 0 ? env : gateEnv, timeoutMs: 1234 },
        mode: 'tail'
      }))
    )
  })
  it('keeps ordinary child environment untouched', async () => {
    const runProcess = vi.fn(async () => ({ code: 0, stdout: '', stderr: '' }))
    const env = { ORCA_CODE_QUALITY_BASE: 'ordinary', FORCE_COLOR: '1' }
    await runTask(
      { steps: [{ program: process.execPath, args: nativeArgs }] },
      { root: '/synthetic', env, runProcess }
    )
    expect(runProcess.mock.calls[0][0].env).toBe(env)
  })
  it('refuses malformed selection and unexpected private readiness arguments before a child starts', async () => {
    const { root, env } = fixture()
    const runProcess = vi.fn()
    await expect(
      runTask(
        { steps: [{ program: process.execPath, args: nativeArgs }] },
        { root, env: {}, privateEnvironment: { ...env, HOME: '/foreign' }, runProcess }
      )
    ).rejects.toThrow()
    const result = await runTask(
      { steps: [{ program: process.execPath, args: [nativeArgs[0], '--runtime=electron'] }] },
      { root, env: {}, privateEnvironment: env, runProcess }
    )
    expect(result.ok).toBe(false)
    expect(runProcess).not.toHaveBeenCalled()
  })
})

function fakeChildren(mode) {
  const children = []
  const calls = []
  const finish = (child, code, signal = null) => {
    if (child.finished) {
      return
    }
    child.finished = true
    child.emit('exit', code, signal)
    let draining = 2
    for (const stream of [child.stdout, child.stderr]) {
      stream.once('end', () => {
        if (--draining === 0) {
          child.closed = true
          child.emit('close', code, signal)
        }
      })
    }
    child.stdout.end()
    child.stderr.end()
  }
  const spawnChild = (command, args, options) => {
    const child = new EventEmitter()
    Object.assign(child, {
      pid: 900000 + children.length,
      stdout: new PassThrough(),
      stderr: new PassThrough(),
      kill: vi.fn()
    })
    calls.push({ command, args, options })
    children.push(child)
    if (mode === 'success') {
      Promise.resolve().then(() => finish(child, 0))
    }
    if (mode === 'failure' && children.length === 1) {
      Promise.resolve().then(() => finish(child, 7))
    }
    return child
  }
  return { children, calls, finish, spawnChild }
}

describe('three build bindings: six Mac leaves', () => {
  async function run(mode, environment, verify) {
    const fake = fakeChildren(mode)
    const exitCode = process.exitCode
    const oldOutputHandlers = [process.stdout, process.stderr].map((s) => s.listeners('error'))
    const oldSignalHandlers = process.listeners('SIGTERM')
    const kills = []
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(process, 'kill').mockImplementation((pid, signal) => {
      kills.push({ pid, signal, allClosed: fake.children.every((c) => c.closed) })
      if (pid < 0 && (mode !== 'cancel' || signal === 'SIGKILL')) {
        const child = fake.children.find((c) => c.pid === -pid)
        if (child) {
          Promise.resolve().then(() => fake.finish(child, null, signal))
        }
      }
      return true
    })
    try {
      const promise = buildNativeForPlatform({
        environment,
        platform: 'darwin',
        spawnChild: fake.spawnChild,
        pnpmInvocation: () => ({
          command: 'synthetic-pnpm',
          prefixArgs: ['--synthetic'],
          shell: false
        })
      })
      if (mode === 'cancel') {
        await vi.advanceTimersByTimeAsync(0)
        const handler = process.listeners('SIGTERM').find((h) => !oldSignalHandlers.includes(h))
        expect(handler).toBeTypeOf('function')
        handler()
        await vi.advanceTimersByTimeAsync(2000)
      }
      await promise
      await verify(fake, kills)
    } finally {
      process.exitCode = exitCode
      for (const [i, stream] of [process.stdout, process.stderr].entries()) {
        for (const handler of stream.listeners('error')) {
          if (!oldOutputHandlers[i].includes(handler)) {
            stream.removeListener('error', handler)
          }
        }
      }
    }
  }
  it('runs all six private leaves through the current pinned Node and exact selected environment', async () => {
    const { env } = fixture()
    await run('success', env, (fake) => {
      expect(fake.calls).toEqual(
        leaves.map((leaf) => ({
          command: process.execPath,
          args: [leaf],
          options: { detached: true, shell: false, stdio: ['ignore', 'pipe', 'pipe'], env }
        }))
      )
      expect(fake.children.every((c) => c.finished)).toBe(true)
    })
  })
  it('preserves the six ordinary pnpm script invocations', async () => {
    await run('success', {}, (fake) => {
      expect(fake.calls).toEqual(
        scripts.map((script) => ({
          command: 'synthetic-pnpm',
          args: ['--synthetic', 'run', script],
          options: { detached: true, shell: false, stdio: ['ignore', 'pipe', 'pipe'] }
        }))
      )
    })
  })
  it('refuses malformed private selection before any leaf starts', async () => {
    const spawnChild = vi.fn()
    await expect(
      buildNativeForPlatform({
        environment: { ORCA_PREPARED_NATIVE_ONLY: '1' },
        platform: 'darwin',
        spawnChild
      })
    ).rejects.toThrow(/selection/)
    expect(spawnChild).not.toHaveBeenCalled()
  })
  it('preserves first failure and cancels/reaps every sibling group', async () => {
    const { env } = fixture()
    await run('failure', env, (fake, kills) => {
      expect(process.exitCode).toBe(7)
      expect(fake.children.every((c) => c.finished)).toBe(true)
      expect(kills.filter((k) => k.pid < 0).map((k) => k.signal)).toEqual(Array(6).fill('SIGTERM'))
    })
  })
  it('escalates cancellation to every group and re-raises only after close', async () => {
    vi.useFakeTimers()
    const { env } = fixture()
    await run('cancel', env, (fake, kills) => {
      expect(kills.filter((k) => k.signal === 'SIGKILL').map((k) => k.pid)).toEqual(
        fake.children.map((c) => -c.pid)
      )
      expect(kills.at(-1)).toEqual({ pid: process.pid, signal: 'SIGTERM', allClosed: true })
    })
  })
})
