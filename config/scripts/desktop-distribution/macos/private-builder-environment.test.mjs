import { localMacBuilderInvocation } from './build-mac-local.mjs'
import { privateMacInputFixture } from './private-mac-input.test-fixture.mjs'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as fs from 'node:fs'
import { join, resolve } from 'node:path'
import { createRequire } from 'node:module'
import { tmpdir } from 'node:os'
const require = createRequire(import.meta.url)
const {
  createPrivateBuilderEnvironment,
  readPrivateBuilderSelection,
  privateSocketScratchPrefix,
  terminalHostChildEnvironment,
  privateMacSigningOptions,
  privateSwiftArguments
} = require('./private-builder-environment.cjs')
const {
  runTerminalHostRoundTrip
} = require('../runtime-verification/verify-packaged-daemon-entry.cjs')
const { readPrivateJsonFile } = require('./private-builder-file.cjs')
const roots = []
const fixture = () => {
  const root = fs.realpathSync(fs.mkdtempSync(join(tmpdir(), 'pbe-')))
  roots.push(root)
  return { root, child: join(root, 'b') }
}
afterEach(() => {
  for (const r of roots.splice(0)) {
    fs.rmSync(r, { recursive: true, force: true })
  }
})

describe('private builder selection boundary', () => {
  it('requires deliberate inherited isolation before composing private Swift execution', () => {
    expect(privateSwiftArguments({})).toEqual([])
    const { child } = fixture()
    const env = createPrivateBuilderEnvironment({ root: child, pathEntries: ['/usr/bin'] })
    expect(() => privateSwiftArguments(env)).toThrow(/explicit inherited isolation/)
    const file = env.ORCA_PRIVATE_BUILD_SELECTION
    const selection = JSON.parse(fs.readFileSync(file, 'utf8'))
    fs.writeFileSync(file, JSON.stringify({ ...selection, swiftSandbox: 'off' }))
    expect(() => privateSwiftArguments(env)).toThrow(/explicit inherited isolation/)
    fs.writeFileSync(file, JSON.stringify({ ...selection, swiftSandbox: 'inherited-seatbelt' }))
    expect(privateSwiftArguments(env)).toEqual([
      '--disable-sandbox',
      '--disable-keychain',
      '--disable-netrc'
    ])
  })
  it.skipIf(process.platform !== 'darwin')(
    'accepts only the current Mac UID text-encoding metadata and omits it from projected children',
    () => {
      const { child } = fixture()
      const env = createPrivateBuilderEnvironment({ root: child, pathEntries: ['/usr/bin'] })
      const value = `0x${process.getuid().toString(16).toUpperCase()}:0:0`
      expect(
        readPrivateBuilderSelection({ ...env, __CF_USER_TEXT_ENCODING: value }).environment
      ).toEqual(env)
      for (const foreign of ['0x0:0:0', value.replace(':0:0', ':1:0'), 'unbounded']) {
        expect(() =>
          readPrivateBuilderSelection({ ...env, __CF_USER_TEXT_ENCODING: foreign })
        ).toThrow(/unexpected environment/)
      }
    }
  )
  it('binds offline Node headers through the supported node-gyp option and refuses header drift', () => {
    const { child } = fixture()
    const env = createPrivateBuilderEnvironment({ root: child, pathEntries: ['/usr/bin'] })
    expect(env.npm_package_config_node_gyp_nodedir).toBe('/usr/local')
    expect(() =>
      readPrivateBuilderSelection({ ...env, npm_package_config_node_gyp_nodedir: '/foreign' })
    ).toThrow(/mismatched/)
    const previous = process.env
    try {
      process.env = env
      const gyp = require('node-gyp')()
      gyp.parseArgv([process.execPath, 'node-gyp', 'rebuild', '--arch=arm64'])
      expect(gyp.opts.nodedir).toBe('/usr/local')
    } finally {
      process.env = previous
    }
    expect(readPrivateBuilderSelection({})).toBeUndefined()
  })
  it('constructs fresh child home/profile/cache/XDG/socket values without inheriting or mutating parent secrets', () => {
    const { child } = fixture()
    const before = { ...process.env }
    const env = createPrivateBuilderEnvironment({ root: child, pathEntries: ['/usr/bin', '/bin'] })
    expect(readPrivateBuilderSelection(env).root).toBe(child)
    expect(env.HOME).toBe(join(child, 'home'))
    for (const k of [
      'ORCA_USER_DATA_PATH',
      'TMPDIR',
      'XDG_CACHE_HOME',
      'XDG_CONFIG_HOME',
      'XDG_DATA_HOME',
      'XDG_STATE_HOME',
      'npm_config_devdir'
    ]) {
      expect(env[k].startsWith(`${child}/`)).toBe(true)
    }
    expect(env.CSC_NAME).toBe('-')
    expect(env.GITHUB_TOKEN).toBeUndefined()
    expect(process.env).toEqual(before)
    expect(privateSocketScratchPrefix(env)).toBe(join(child, 's', 'oth-'))
    expect(() => privateSocketScratchPrefix(env, '/tmp/else-')).toThrow()
    expect(() =>
      createPrivateBuilderEnvironment({ root: child, pathEntries: ['/usr/bin'] })
    ).toThrow()
  })
  it('uses the validated child environment at the terminal hook and refuses before scratch/spawn', async () => {
    const { child } = fixture()
    const env = createPrivateBuilderEnvironment({ root: child, pathEntries: ['/usr/bin'] })
    const childEnv = terminalHostChildEnvironment(
      { ...env, ELECTRON_RUN_AS_NODE: '1' },
      join(child, 's/unused')
    )
    expect(childEnv).toEqual(env)
    expect(
      terminalHostChildEnvironment({ HOME: '/synthetic/ordinary' }, '/synthetic/scratch')
    ).toEqual({
      HOME: '/synthetic/ordinary',
      SHELL: '/bin/sh',
      ORCA_USER_DATA_PATH: '/synthetic/scratch/user-data'
    })
    const before = fs.readdirSync(env.ORCA_PRIVATE_SOCKET_ROOT)
    await expect(
      runTerminalHostRoundTrip({
        command: ['forbidden-synthetic-command'],
        environment: { ...env, HOME: '/foreign' }
      })
    ).rejects.toThrow(/mismatched HOME/)
    await expect(
      runTerminalHostRoundTrip({
        command: ['forbidden-synthetic-command'],
        environment: env,
        scratchPrefix: '/outside/'
      })
    ).rejects.toThrow(/outside/)
    expect(fs.readdirSync(env.ORCA_PRIVATE_SOCKET_ROOT)).toEqual(before)
  })
  it('fails closed when private controls lose their selection file instead of reverting to defaults', () => {
    for (const key of [
      'ORCA_PREPARED_NATIVE_ONLY',
      'ORCA_PRIVATE_PINNED_ACQUISITION',
      'ORCA_PRIVATE_BUILD_ROOT'
    ]) {
      expect(() => readPrivateBuilderSelection({ [key]: '1' })).toThrow(/missing selection/)
    }
  })
  it('pins private wrapper publication/output and refuses missing or altered selection before builder execution', () => {
    const { root, child } = fixture()
    const { dist, macBuild } = privateMacInputFixture(root)
    const env = createPrivateBuilderEnvironment({
      root: child,
      pathEntries: ['/usr/bin'],
      macBuild
    })
    const identity = { commit: 'synthetic', version: '1.4.214-local.synthetic' }
    const ordinary = [
      'exec',
      'electron-builder',
      '--config',
      'config/electron-builder.config.cjs',
      '--mac'
    ]
    expect(localMacBuilderInvocation({}, identity)).toEqual({
      program: process.platform === 'win32' ? 'pnpm.cmd' : 'pnpm',
      args: ordinary,
      environment: {
        ORCA_BUILD_COMMIT: identity.commit,
        ORCA_LOCAL_BUILD_VERSION: identity.version
      }
    })
    const invocation = localMacBuilderInvocation(env, identity, { root })
    expect(invocation.program).toBe(process.execPath)
    expect(invocation.environment).toEqual({
      ...env,
      ORCA_BUILD_COMMIT: identity.commit,
      ORCA_LOCAL_BUILD_VERSION: identity.version
    })
    expect(invocation.args).toEqual([
      resolve(root, 'node_modules/electron-builder/cli.js'),
      ...ordinary.slice(2),
      '--dir',
      '--arm64',
      '--publish',
      'never',
      `-c.directories.output=${child}/output`,
      `-c.electronDist=${dist}`
    ])
    for (const key of ['ORCA_PRIVATE_BUILD_OUTPUT', 'ORCA_PRIVATE_BUILD_PUBLISH']) {
      expect(() =>
        localMacBuilderInvocation({ ...env, [key]: undefined }, identity, { root })
      ).toThrow(/mismatched/)
      expect(() =>
        localMacBuilderInvocation({ ...env, [key]: 'outside-or-publish-always' }, identity, {
          root
        })
      ).toThrow(/mismatched/)
    }
    const file = env.ORCA_PRIVATE_BUILD_SELECTION
    const selection = JSON.parse(fs.readFileSync(file, 'utf8'))
    for (const change of [
      { output: undefined },
      { output: '/outside' },
      { publish: undefined },
      { publish: 'always' }
    ]) {
      fs.writeFileSync(file, JSON.stringify({ ...selection, ...change }))
      expect(() => localMacBuilderInvocation(env, identity, { root })).toThrow(
        /output\/publication/
      )
    }
  })
  it('selects supported unsigned outer-app signing without changing explicit ad-hoc helper authority', () => {
    const { child } = fixture()
    const env = createPrivateBuilderEnvironment({ root: child, pathEntries: ['/usr/bin'] })
    expect(privateMacSigningOptions({})).toEqual({})
    expect(privateMacSigningOptions(env)).toEqual({ identity: null })
    expect(env.CSC_NAME).toBe('-')
    expect(env.ORCA_COMPUTER_MACOS_SIGN_IDENTITY).toBe('-')
    expect(() => privateMacSigningOptions({ ...env, CSC_KEYCHAIN: '/foreign' })).toThrow(
      /unexpected environment key/
    )
  })
  it('keeps ordinary default selection/socket behavior', () => {
    expect(readPrivateBuilderSelection({ CSC_LINK: 'synthetic-unused' })).toBeUndefined()
    expect(privateSocketScratchPrefix({})).toBe('/tmp/oth-')
    expect(privateSocketScratchPrefix({}, '/tmp/custom-')).toBe('/tmp/custom-')
  })
  it.each(['HOME', 'ORCA_USER_DATA_PATH', 'TMPDIR', 'XDG_CONFIG_HOME', 'PATH', 'CSC_NAME'])(
    'refuses mismatched %s before hooks',
    (key) => {
      const { child } = fixture()
      const env = createPrivateBuilderEnvironment({ root: child, pathEntries: ['/usr/bin'] })
      expect(() => readPrivateBuilderSelection({ ...env, [key]: '/foreign' })).toThrow()
    }
  )
  it('refuses inherited auth keys, directory aliases and invalid/long roots', () => {
    const { root, child } = fixture()
    const env = createPrivateBuilderEnvironment({ root: child, pathEntries: ['/usr/bin'] })
    expect(() => readPrivateBuilderSelection({ ...env, CSC_LINK: 'synthetic-secret' })).toThrow(
      /unexpected environment key/
    )
    fs.rmdirSync(env.HOME)
    fs.symlinkSync(root, env.HOME)
    expect(() => readPrivateBuilderSelection(env)).toThrow()
    expect(() =>
      createPrivateBuilderEnvironment({
        root: join(root, 'x'.repeat(100)),
        pathEntries: ['/usr/bin']
      })
    ).toThrow(/long/)
    expect(() =>
      createPrivateBuilderEnvironment({ root: '/tmp/../foreign', pathEntries: ['/usr/bin'] })
    ).toThrow()
    expect(() =>
      createPrivateBuilderEnvironment({ root: join(root, 'new'), pathEntries: ['relative'] })
    ).toThrow()
  })
  it.each([
    'link',
    'directory',
    'mode',
    'oversized',
    'foreign-owner',
    'special',
    'changed-identity'
  ])('rejects %s descriptor before content reader', (kind) => {
    const { child } = fixture()
    const env = createPrivateBuilderEnvironment({ root: child, pathEntries: ['/usr/bin'] })
    const file = env.ORCA_PRIVATE_BUILD_SELECTION
    const read = vi.fn(fs.readSync)
    const io = { ...fs, readSync: read }
    if (kind === 'link') {
      const foreign = join(fixture().root, 'foreign')
      fs.writeFileSync(foreign, 'not read')
      fs.unlinkSync(file)
      fs.symlinkSync(foreign, file)
    }
    if (kind === 'directory') {
      fs.unlinkSync(file)
      fs.mkdirSync(file)
    }
    if (kind === 'mode') {
      fs.chmodSync(file, 0o644)
    }
    if (kind === 'oversized') {
      fs.writeFileSync(file, ' '.repeat(16385))
    }
    if (kind === 'foreign-owner' || kind === 'special') {
      io.lstatSync = (value) => {
        const s = fs.lstatSync(value)
        return value === file
          ? Object.assign(
              Object.create(s),
              kind === 'foreign-owner' ? { uid: s.uid + 1 } : { isFile: () => false }
            )
          : s
      }
    }
    if (kind === 'changed-identity') {
      io.fstatSync = (fd) => {
        const s = fs.fstatSync(fd)
        return Object.assign(Object.create(s), { ino: s.ino + 1 })
      }
    }
    expect(() => readPrivateJsonFile(child, file, io)).toThrow()
    expect(read).not.toHaveBeenCalled()
  })
  it('rejects aliased creation parents before creating child state', () => {
    const { root } = fixture()
    const alias = join(root, 'alias')
    fs.symlinkSync(fixture().root, alias)
    expect(() =>
      createPrivateBuilderEnvironment({ root: join(alias, 'b'), pathEntries: ['/usr/bin'] })
    ).toThrow(/aliased/)
    expect(fs.existsSync(join(alias, 'b'))).toBe(false)
  })
  it('checks identity after the bounded read before parsing changed contents', () => {
    const { child } = fixture()
    const env = createPrivateBuilderEnvironment({ root: child, pathEntries: ['/usr/bin'] })
    let calls = 0
    const io = {
      ...fs,
      fstatSync: (fd) => {
        const value = fs.fstatSync(fd)
        return ++calls === 1 ? value : Object.assign(Object.create(value), { ino: value.ino + 1 })
      }
    }
    expect(() => readPrivateJsonFile(child, env.ORCA_PRIVATE_BUILD_SELECTION, io)).toThrow(
      /changed during read/
    )
  })
  it('refuses a foreign selection path before opening it', () => {
    const { child } = fixture()
    const env = createPrivateBuilderEnvironment({ root: child, pathEntries: ['/usr/bin'] })
    expect(() =>
      readPrivateBuilderSelection({
        ...env,
        ORCA_PRIVATE_BUILD_SELECTION: join(fixture().root, 'selection.json')
      })
    ).toThrow(/outside/)
  })
})
