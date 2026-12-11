import privateBuilder from './private-builder-environment.cjs'
import { execFileSync } from 'node:child_process'
import {
  closeSync,
  constants,
  lstatSync,
  openSync,
  readSync,
  readdirSync,
  readFileSync,
  realpathSync
} from 'node:fs'
import { join, resolve } from 'node:path'

export function createLocalBuildVersion(baseVersion, timestamp, commit) {
  if (!/^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$/.test(baseVersion)) {
    throw new Error(`Package version is not valid semver: ${baseVersion}`)
  }
  if (!Number.isSafeInteger(timestamp) || timestamp <= 0) {
    throw new Error('Local build timestamp is invalid.')
  }
  const sanitizedCommit = commit.replace(/[^0-9A-Za-z-]/g, '').slice(0, 12)
  if (!sanitizedCommit) {
    throw new Error('Git commit identity is empty.')
  }
  const suffix = `local.${timestamp}.${sanitizedCommit}`
  return baseVersion.includes('-') ? `${baseVersion}.${suffix}` : `${baseVersion}-${suffix}`
}

export function getLocalBuildIdentity() {
  const packageJson = JSON.parse(readFileSync(resolve('package.json'), 'utf8'))
  const commit = execFileSync('git', ['rev-parse', '--short=12', 'HEAD'], {
    encoding: 'utf8'
  }).trim()
  return {
    commit,
    version: createLocalBuildVersion(packageJson.version, Date.now(), commit)
  }
}

function selectedElectronDist(selection, root) {
  const selected = selection.macBuild
  if (
    !selected ||
    typeof selected !== 'object' ||
    Object.keys(selected).sort().join(',') !== 'arch,electronDist,target' ||
    selected.target !== 'dir' ||
    selected.arch !== 'arm64' ||
    typeof selected.electronDist !== 'string'
  ) {
    throw new Error('Missing or alternate private Mac target selection')
  }
  const version = JSON.parse(
    readFileSync(resolve(root, 'node_modules/electron/package.json'), 'utf8')
  ).version
  const dist = realpathSync(resolve(root, 'node_modules/electron/dist'))
  const executable = join(dist, 'Electron.app/Contents/MacOS/Electron')
  if (
    version !== '45.4.1' ||
    selected.electronDist !== dist ||
    !lstatSync(dist).isDirectory() ||
    readFileSync(join(dist, 'version'), 'utf8').trim().replace(/^v/, '') !== version ||
    !lstatSync(join(dist, 'Electron.app')).isDirectory() ||
    !lstatSync(executable).isFile() ||
    readdirSync(dist).some((name) => /\.zip$/i.test(name))
  ) {
    throw new Error('Private Electron distribution is not the reviewed unpacked input')
  }
  const fd = openSync(executable, constants.O_RDONLY | constants.O_NOFOLLOW)
  try {
    const header = Buffer.alloc(8)
    if (
      readSync(fd, header, 0, header.length, 0) !== header.length ||
      header.readUInt32LE(0) !== 0xfeedfacf ||
      header.readUInt32LE(4) !== 0x0100000c
    ) {
      throw new Error('Private Electron input is not the selected arm64 Mach-O')
    }
  } finally {
    closeSync(fd)
  }
  return dist
}

export function localMacBuilderInvocation(environment, identity, { root = process.cwd() } = {}) {
  const selection = privateBuilder.readPrivateBuilderSelection(environment)
  const args = ['--config', 'config/electron-builder.config.cjs', '--mac']
  const childEnvironment = {
    ...(selection?.environment ?? environment),
    ORCA_BUILD_COMMIT: identity.commit,
    ORCA_LOCAL_BUILD_VERSION: identity.version
  }
  if (selection) {
    if (process.platform !== 'darwin' || process.arch !== 'arm64') {
      throw new Error('Private Mac packaging requires a matching darwin-arm64 host')
    }
    const electronDist = selectedElectronDist(selection, root)
    const manifest = JSON.parse(
      readFileSync(resolve(root, 'node_modules/electron-builder/package.json'), 'utf8')
    )
    if (manifest.bin?.['electron-builder'] !== './cli.js') {
      throw new Error('Unreviewed private electron-builder launcher')
    }
    privateBuilder.readPrivateBuilderSelection(childEnvironment)
    return {
      program: process.execPath,
      args: [
        resolve(root, 'node_modules/electron-builder/cli.js'),
        ...args,
        '--dir',
        '--arm64',
        '--publish',
        'never',
        `-c.directories.output=${selection.output}`,
        `-c.electronDist=${electronDist}`
      ],
      environment: childEnvironment
    }
  }
  return {
    program: process.platform === 'win32' ? 'pnpm.cmd' : 'pnpm',
    args: ['exec', 'electron-builder', ...args],
    environment: childEnvironment
  }
}

if (process.argv[1] && resolve(process.argv[1]) === resolve(import.meta.filename)) {
  privateBuilder.readPrivateBuilderSelection(process.env)
  const identity = getLocalBuildIdentity()
  const invocation = localMacBuilderInvocation(process.env, identity)
  console.log(`[build:mac] local update version ${identity.version}`)
  execFileSync(invocation.program, invocation.args, {
    env: invocation.environment,
    stdio: 'inherit'
  })
}
