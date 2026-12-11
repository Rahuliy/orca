const { readPrivateJsonFile } = require('../../desktop-distribution/macos/private-builder-file.cjs')
const { readFileSync, realpathSync, statSync } = require('node:fs')
const { createHash } = require('node:crypto')
const { join, resolve } = require('node:path')
const { nodePtyBuildArtifactPaths } = require('./native-build-entry.cjs')
const {
  readPrivateBuilderSelection
} = require('../../desktop-distribution/macos/private-builder-environment.cjs')

function preparedNativeOnly(env = process.env) {
  readPrivateBuilderSelection(env)
  return env.ORCA_PREPARED_NATIVE_ONLY === '1'
}
function requirePreparedNativeInputs({
  root,
  runtime,
  platform = process.platform,
  arch = process.arch,
  env = process.env
}) {
  if (!preparedNativeOnly(env)) {
    return false
  }
  const refuse = (message) => {
    throw new Error(`Prepared native inputs refused: ${message}`)
  }
  const selection = readPrivateBuilderSelection(env)
  if (!selection || platform !== 'darwin') {
    refuse('prepared-only requires a private Mac selection')
  }
  const manifest = readPrivateJsonFile(selection.root, env.ORCA_PREPARED_NATIVE_MANIFEST)
  if (
    manifest.version !== 1 ||
    manifest.state !== 'prepared' ||
    manifest.root !== resolve(root) ||
    manifest.platform !== platform ||
    manifest.arch !== arch ||
    !manifest.runtimes?.includes(runtime)
  ) {
    refuse('unknown or mismatched preparation')
  }
  const required = [
    ...nodePtyBuildArtifactPaths(join(root, 'node_modules/node-pty'), platform),
    join(root, 'native/provider-exec/.build', `${platform}-${arch}`, 'orca-provider-exec'),
    join(root, 'native/provider-exec/.build', `${platform}-${arch}`, 'orca-provider-exec.sha256'),
    join(root, 'native/provider-exec/provider-exec.c'),
    join(root, 'config/scripts/native-build/posix/build-provider-exec.mjs')
  ]
  if (runtime === 'electron') {
    const electron = join(root, 'node_modules/electron')
    const executable =
      platform === 'darwin'
        ? 'Electron.app/Contents/MacOS/Electron'
        : platform === 'win32'
          ? 'electron.exe'
          : 'electron'
    required.push(
      join(electron, 'package.json'),
      join(electron, 'path.txt'),
      join(electron, 'dist/version'),
      join(electron, 'dist', executable)
    )
    if (platform === 'darwin') {
      required.push(
        join(root, 'out/native/orca_menu_dead_key.node'),
        join(root, 'native/macos-menu-dead-key/binding.gyp'),
        join(root, 'native/macos-menu-dead-key/menu-dead-key.m')
      )
    }
  }
  if (!manifest.files || typeof manifest.files !== 'object') {
    refuse('unknown file identities')
  }
  for (const file of required) {
    const expected = manifest.files[file]
    try {
      const s = statSync(file)
      if (
        !s.isFile() ||
        !expected ||
        expected.realpath !== realpathSync(file) ||
        !/^[a-f0-9]{64}$/.test(expected.sha256) ||
        createHash('sha256').update(readFileSync(file)).digest('hex') !== expected.sha256
      ) {
        refuse(`missing or stale ${file}`)
      }
    } catch (error) {
      refuse(`unreadable or mismatched ${file}: ${error.message}`)
    }
  }
  const target = `${platform}-${arch}`
  const fingerprint = createHash('sha256').update(`${target}\0xcrun-clang\0\0`)
  for (const file of [
    'native/provider-exec/provider-exec.c',
    'config/scripts/native-build/posix/build-provider-exec.mjs'
  ]) {
    fingerprint.update('\0').update(readFileSync(join(root, file)))
  }
  if (
    readFileSync(
      join(root, 'native/provider-exec/.build', target, 'orca-provider-exec.sha256'),
      'utf8'
    ) !== fingerprint.digest('hex')
  ) {
    refuse('stale provider-exec input fingerprint')
  }
  if (runtime === 'electron') {
    const electron = join(root, 'node_modules/electron')
    const version = JSON.parse(readFileSync(join(electron, 'package.json'), 'utf8')).version
    const executable =
      platform === 'darwin'
        ? 'Electron.app/Contents/MacOS/Electron'
        : platform === 'win32'
          ? 'electron.exe'
          : 'electron'
    if (
      readFileSync(join(electron, 'path.txt'), 'utf8') !== executable ||
      readFileSync(join(electron, 'dist/version'), 'utf8').trim().replace(/^v/, '') !== version
    ) {
      refuse('Electron layout needs repair')
    }
  }
  if (runtime === 'electron') {
    const addon = statSync(join(root, 'out/native/orca_menu_dead_key.node'))
    const sources = ['binding.gyp', 'menu-dead-key.m'].map(
      (name) => statSync(join(root, 'native/macos-menu-dead-key', name)).mtimeMs
    )
    if (addon.mtimeMs < Math.max(...sources)) {
      refuse('stale Mac menu helper')
    }
  }
  return true
}
function requirePreparedElectronInputs(root, platform, arch, force, env = process.env) {
  const prepared = requirePreparedNativeInputs({ root, runtime: 'electron', platform, arch, env })
  if (prepared && force) {
    throw new Error('Prepared-only Electron inputs refuse forced/cross-host rebuild')
  }
  return prepared
}
function assertNativeRepairAllowed(prepared) {
  if (prepared) {
    throw new Error('Prepared Electron inputs failed native checks; no repair or rebuild')
  }
}
module.exports = {
  preparedNativeOnly,
  requirePreparedNativeInputs,
  requirePreparedElectronInputs,
  assertNativeRepairAllowed
}
