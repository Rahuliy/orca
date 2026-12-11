import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  mkdirSync,
  mkdtempSync,
  realpathSync,
  writeFileSync,
  readFileSync,
  rmSync,
  utimesSync
} from 'node:fs'
import { join, dirname } from 'node:path'
import { createHash } from 'node:crypto'
import { createRequire } from 'node:module'
import { tmpdir } from 'node:os'
import {
  ensureNativeRuntimeEntry,
  ensureNodeRuntime,
  ensureElectronRuntime
} from './ensure-native-runtime.mjs'
const require = createRequire(import.meta.url)
const {
  createPrivateBuilderEnvironment
} = require('../../desktop-distribution/macos/private-builder-environment.cjs')
const {
  requirePreparedNativeInputs,
  requirePreparedElectronInputs,
  assertNativeRepairAllowed
} = require('./prepared-native-inputs.cjs')
const {
  runElectronBuilderNativeRebuild,
  buildNativeRebuildArgs
} = require('../../desktop-distribution/runtime-verification/electron-builder-native-rebuild.cjs')
const roots = []
const hash = (b) => createHash('sha256').update(b).digest('hex')
function fixture() {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), 'pni-')))
  roots.push(dir)
  const root = join(dir, 'r')
  mkdirSync(root)
  const env = createPrivateBuilderEnvironment({ root: join(dir, 'b'), pathEntries: ['/usr/bin'] })
  const paths = [
    'node_modules/node-pty/build/Release/pty.node',
    'node_modules/node-pty/build/Release/spawn-helper',
    'native/provider-exec/.build/darwin-arm64/orca-provider-exec',
    'native/provider-exec/.build/darwin-arm64/orca-provider-exec.sha256',
    'native/provider-exec/provider-exec.c',
    'config/scripts/native-build/posix/build-provider-exec.mjs',
    'node_modules/electron/package.json',
    'node_modules/electron/path.txt',
    'node_modules/electron/dist/version',
    'node_modules/electron/dist/Electron.app/Contents/MacOS/Electron',
    'out/native/orca_menu_dead_key.node',
    'native/macos-menu-dead-key/binding.gyp',
    'native/macos-menu-dead-key/menu-dead-key.m'
  ]
  for (const name of paths) {
    mkdirSync(dirname(join(root, name)), { recursive: true })
    writeFileSync(join(root, name), 'synthetic input')
  }
  writeFileSync(
    join(root, 'node_modules/electron/package.json'),
    JSON.stringify({ version: '45.4.1' })
  )
  writeFileSync(
    join(root, 'node_modules/electron/path.txt'),
    'Electron.app/Contents/MacOS/Electron'
  )
  writeFileSync(join(root, 'node_modules/electron/dist/version'), '45.4.1')
  const fp = createHash('sha256').update('darwin-arm64\0xcrun-clang\0\0')
  for (const name of [
    'native/provider-exec/provider-exec.c',
    'config/scripts/native-build/posix/build-provider-exec.mjs'
  ]) {
    fp.update('\0').update(readFileSync(join(root, name)))
  }
  writeFileSync(
    join(root, 'native/provider-exec/.build/darwin-arm64/orca-provider-exec.sha256'),
    fp.digest('hex')
  )
  utimesSync(
    join(root, 'out/native/orca_menu_dead_key.node'),
    new Date(Date.now() + 1000),
    new Date(Date.now() + 1000)
  )
  const manifest = {
    version: 1,
    state: 'prepared',
    root,
    platform: 'darwin',
    arch: 'arm64',
    runtimes: ['node', 'electron'],
    files: Object.fromEntries(
      paths.map((name) => {
        const file = join(root, name)
        return [file, { realpath: realpathSync(file), sha256: hash(readFileSync(file)) }]
      })
    )
  }
  const save = () =>
    writeFileSync(env.ORCA_PREPARED_NATIVE_MANIFEST, JSON.stringify(manifest), { mode: 0o600 })
  save()
  return { root, env, manifest, save, paths }
}
afterEach(() => {
  for (const r of roots.splice(0)) {
    rmSync(r, { recursive: true, force: true })
  }
})
describe('prepared-only native entry boundaries', () => {
  it.each([
    'missing-file',
    'stale-file',
    'unknown',
    'runtime',
    'version-layout',
    'provider-stamp',
    'menu-stale'
  ])('holds %s before either entry can reach generation, repair or tool launch', (kind) => {
    const f = fixture()
    if (kind === 'missing-file') {
      rmSync(join(f.root, f.paths[0]))
    }
    if (kind === 'stale-file') {
      writeFileSync(join(f.root, f.paths[0]), 'changed')
    }
    if (kind === 'unknown') {
      f.manifest.state = 'unknown'
      f.save()
    }
    if (kind === 'runtime') {
      f.manifest.runtimes = []
      f.save()
    }
    if (kind === 'version-layout') {
      writeFileSync(join(f.root, 'node_modules/electron/path.txt'), 'wrong')
      f.manifest.files[join(f.root, 'node_modules/electron/path.txt')].sha256 = hash('wrong')
      f.save()
    }
    if (kind === 'provider-stamp') {
      const file = join(f.root, f.paths[3])
      writeFileSync(file, 'wrong')
      f.manifest.files[file].sha256 = hash('wrong')
      f.save()
    }
    if (kind === 'menu-stale') {
      utimesSync(join(f.root, 'out/native/orca_menu_dead_key.node'), new Date(0), new Date(0))
    }
    const forbidden = vi.fn(() => {
      throw new Error('forbidden effect')
    })
    expect(() =>
      ensureNativeRuntimeEntry({
        root: f.root,
        env: f.env,
        selectedRuntime: 'electron',
        checkOnly: false,
        effects: { provider: forbidden, node: forbidden, electron: forbidden, menu: forbidden }
      })
    ).toThrow(/refused/)
    expect(() =>
      runElectronBuilderNativeRebuild({ platform: 'darwin', arch: 'arm64' }, forbidden, {
        environment: f.env,
        projectDir: f.root
      })
    ).toThrow(/refused/)
    expect(forbidden).not.toHaveBeenCalled()
  })
  it('accepts exact descriptors but never generates provider output in prepared-only entry', () => {
    const f = fixture()
    const provider = vi.fn()
    const node = vi.fn()
    const electron = vi.fn()
    const menu = vi.fn()
    expect(requirePreparedNativeInputs({ root: f.root, runtime: 'electron', env: f.env })).toBe(
      true
    )
    ensureNativeRuntimeEntry({
      root: f.root,
      env: f.env,
      selectedRuntime: 'electron',
      checkOnly: false,
      effects: { provider, node, electron, menu }
    })
    expect(provider).not.toHaveBeenCalled()
    expect(electron).toHaveBeenCalledWith(true)
    expect(menu).toHaveBeenCalledWith(true)
    const runner = vi.fn()
    runElectronBuilderNativeRebuild({ platform: 'darwin', arch: 'arm64' }, runner, {
      environment: f.env,
      projectDir: f.root
    })
    expect(runner.mock.calls[0][1]).not.toContain('--force')
  })
  it('refuses forced starts and failed/unknown readiness without fallback, keeping normal defaults', () => {
    const f = fixture()
    const effect = vi.fn()
    expect(() =>
      ensureNativeRuntimeEntry({
        root: f.root,
        env: f.env,
        force: true,
        selectedRuntime: 'node',
        effects: { provider: effect, node: effect }
      })
    ).toThrow(/forced|force/)
    for (const check of [
      () => ({ ok: false, failures: [] }),
      () => {
        throw new Error('unknown probe')
      }
    ]) {
      expect(() =>
        ensureNodeRuntime(true, { check, stale: () => null, rebuild: effect, verify: effect })
      ).toThrow()
      expect(() =>
        ensureElectronRuntime(true, { check, stale: () => null, repair: effect })
      ).toThrow()
    }
    expect(effect).not.toHaveBeenCalled()
    const provider = vi.fn(),
      node = vi.fn()
    ensureNativeRuntimeEntry({
      env: {},
      selectedRuntime: 'node',
      checkOnly: false,
      effects: { provider, node }
    })
    expect(provider).toHaveBeenCalledTimes(1)
    expect(node).toHaveBeenCalledWith(false)
    expect(
      buildNativeRebuildArgs(
        { platform: 'darwin', arch: 'arm64' },
        { environment: {}, hostPlatform: 'darwin', hostArch: 'arm64' }
      )
    ).toContain('--force')
  })
  it('retains ordinary failed-readiness repair behavior with synthetic downstream only', () => {
    const rebuild = vi.fn(),
      verify = vi.fn(),
      repair = vi.fn()
    const failed = {
      ok: false,
      failures: [{ moduleName: 'node-pty', message: 'synthetic unavailable' }],
      stderr: ''
    }
    ensureNodeRuntime(false, { check: () => failed, stale: () => null, rebuild, verify })
    expect(rebuild).toHaveBeenCalledWith(['node-pty'])
    expect(verify).toHaveBeenCalledTimes(1)
    let reads = 0
    ensureElectronRuntime(false, {
      check: () => (++reads === 1 ? failed : { ok: true }),
      stale: () => null,
      repair
    })
    expect(repair).toHaveBeenCalledTimes(1)
    expect(reads).toBe(2)
  })
  it('holds the direct rebuild guard on failed readiness and refuses force before repair', () => {
    const f = fixture()
    const forbidden = vi.fn()
    const attempt = (force) => {
      const prepared = requirePreparedElectronInputs(f.root, 'darwin', 'arm64', force, f.env)
      assertNativeRepairAllowed(prepared)
      forbidden()
    }
    expect(() => attempt(true)).toThrow(/forced/)
    expect(() => attempt(false)).toThrow(/no repair/)
    expect(forbidden).not.toHaveBeenCalled()
    expect(() => assertNativeRepairAllowed(false)).not.toThrow()
  })
  it('keeps shebangs and places both preparation guards before dangerous top-level paths', () => {
    const ensure = readFileSync(new URL('./ensure-native-runtime.mjs', import.meta.url), 'utf8')
    const rebuild = readFileSync(new URL('./rebuild-native-deps.mjs', import.meta.url), 'utf8')
    expect(ensure.startsWith('#!/usr/bin/env node\n')).toBe(true)
    expect(rebuild.startsWith('#!/usr/bin/env node\n')).toBe(true)
    expect(rebuild.indexOf('const preparedOnly = requirePreparedElectronInputs(')).toBeLessThan(
      rebuild.indexOf('ensureElectronPackageInstalled()')
    )
  })
})
