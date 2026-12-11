const { readPrivateJsonFile } = require('./private-builder-file.cjs')
const { mkdirSync, realpathSync, statSync, writeFileSync } = require('node:fs')
const { join, resolve, isAbsolute, relative, delimiter, dirname } = require('node:path')

const FLAG = 'ORCA_PRIVATE_BUILD_SELECTION'
const FIXED = {
  LANG: 'C.UTF-8',
  SHELL: '/bin/sh',
  ORCA_BACKGROUND_LAUNCH: '1',
  pnpm_config_verify_deps_before_run: 'error',
  PNPM_CONFIG_VERIFY_DEPS_BEFORE_RUN: 'error',
  pnpm_config_offline: 'true',
  npm_config_offline: 'true',
  COREPACK_ENABLE_NETWORK: '0',
  npm_config_manage_package_manager_versions: 'false',
  pnpm_config_manage_package_manager_versions: 'false',
  npm_package_config_node_gyp_nodedir: '/usr/local',
  CSC_NAME: '-',
  ORCA_COMPUTER_MACOS_SIGN_IDENTITY: '-',
  CSC_IDENTITY_AUTO_DISCOVERY: 'false',
  ORCA_MAC_RELEASE: '0',
  ORCA_MAC_HOURLY: '0',
  ORCA_MAC_ADHOC: '0',
  ORCA_PREPARED_NATIVE_ONLY: '1',
  ORCA_PRIVATE_BUILD_PUBLISH: 'never'
}
const DIRECTORIES = {
  HOME: 'home',
  ORCA_PRIVATE_BUILD_OUTPUT: 'output',
  ORCA_USER_DATA_PATH: 'profile',
  TMPDIR: 'tmp',
  TEMP: 'tmp',
  TMP: 'tmp',
  XDG_CACHE_HOME: 'cache',
  XDG_CONFIG_HOME: 'config',
  XDG_DATA_HOME: 'data',
  XDG_STATE_HOME: 'state',
  ELECTRON_CACHE: 'cache/electron',
  ELECTRON_BUILDER_CACHE: 'cache/builder',
  npm_config_cache: 'cache/npm',
  npm_config_devdir: 'cache/node-gyp',
  CLANG_MODULE_CACHE_PATH: 'cache/clang',
  SWIFTPM_MODULECACHE_OVERRIDE: 'cache/swift',
  ORCA_NODE_RUNTIME_CACHE_DIR: 'cache/node',
  ORCA_PRIVATE_SOCKET_ROOT: 's'
}
function refuse(message) {
  throw new Error(`Private builder isolation refused: ${message}`)
}
function inside(root, value) {
  const rel = relative(root, value)
  return rel && !rel.startsWith('..') && !isAbsolute(rel)
}
function checkRoot(root) {
  if (!isAbsolute(root) || resolve(root) !== root || root === resolve(root, '..')) {
    refuse('invalid root')
  }
  if (Buffer.byteLength(join(root, 's', 'oth-XXXXXX', 'd.sock')) > 90) {
    refuse('socket root is too long')
  }
}
function expectedEnvironment(root, paths) {
  if (
    !Array.isArray(paths) ||
    !paths.length ||
    paths.some(
      (p) => typeof p !== 'string' || !isAbsolute(p) || p.includes(delimiter) || /[\0\r\n]/.test(p)
    )
  ) {
    refuse('invalid PATH')
  }
  return {
    ...FIXED,
    ...Object.fromEntries(
      Object.entries(DIRECTORIES).map(([key, path]) => [key, join(root, path)])
    ),
    PATH: paths.join(delimiter),
    [FLAG]: join(root, 'selection.json'),
    ORCA_PRIVATE_BUILD_ROOT: root,
    ORCA_PREPARED_NATIVE_MANIFEST: join(root, 'native-inputs.json')
  }
}
function createPrivateBuilderEnvironment({ root, pathEntries, macBuild, swiftSandbox }) {
  checkRoot(root)
  const environment = expectedEnvironment(root, pathEntries)
  if (realpathSync(dirname(root)) !== dirname(root)) {
    refuse('aliased root parent')
  }
  // A pre-existing home/profile cannot be certified fresh by this entry.
  mkdirSync(root, { mode: 0o700 })
  for (const path of new Set(Object.values(DIRECTORIES))) {
    mkdirSync(join(root, path), { recursive: true, mode: 0o700 })
  }
  writeFileSync(
    environment[FLAG],
    JSON.stringify({
      version: 1,
      root,
      pathEntries,
      ...(macBuild === undefined ? {} : { macBuild }),
      ...(swiftSandbox === undefined ? {} : { swiftSandbox }),
      output: join(root, 'output'),
      publish: 'never'
    }),
    {
      flag: 'wx',
      mode: 0o600
    }
  )
  return environment
}
function readPrivateBuilderSelection(environment = process.env) {
  if (!environment[FLAG]) {
    if (
      [
        'ORCA_PRIVATE_BUILD_ROOT',
        'ORCA_PRIVATE_SOCKET_ROOT',
        'ORCA_PREPARED_NATIVE_MANIFEST',
        'ORCA_PRIVATE_PINNED_ACQUISITION',
        'ORCA_PREPARED_NATIVE_ONLY'
      ].some((key) => environment[key] && environment[key] !== '0')
    ) {
      refuse('missing selection file for private controls')
    }
    return undefined
  }
  const ownedRoot = environment.ORCA_PRIVATE_BUILD_ROOT
  if (typeof ownedRoot !== 'string') {
    refuse('missing owned root')
  }
  checkRoot(ownedRoot)
  if (environment[FLAG] !== join(ownedRoot, 'selection.json')) {
    refuse('selection file outside root')
  }
  const selection = readPrivateJsonFile(ownedRoot, environment[FLAG])
  const { root, pathEntries } = selection
  if (root !== ownedRoot) {
    refuse('foreign root')
  }
  if (selection.version !== 1 || typeof root !== 'string') {
    refuse('unknown selection')
  }
  checkRoot(root)
  if (selection.output !== join(root, 'output') || selection.publish !== 'never') {
    refuse('missing or mismatched private output/publication selection')
  }
  const expected = expectedEnvironment(root, pathEntries)
  if (environment[FLAG] !== expected[FLAG]) {
    refuse('selection outside root')
  }
  for (const [key, value] of Object.entries(expected)) {
    if (environment[key] !== value) {
      refuse(`mismatched ${key}`)
    }
  }
  for (const path of [root, ...new Set(Object.values(DIRECTORIES).map((p) => join(root, p)))]) {
    const s = statSync(path)
    if (
      !s.isDirectory() ||
      realpathSync(path) !== path ||
      s.mode & 0o077 ||
      (process.getuid && s.uid !== process.getuid())
    ) {
      refuse('unowned or linked isolation directory')
    }
  }
  for (const key of Object.keys(environment)) {
    if (key in expected) {
      continue
    }
    if (
      key === '__CF_USER_TEXT_ENCODING' &&
      process.platform === 'darwin' &&
      new RegExp(`^0x${process.getuid().toString(16)}:0:0$`, 'i').test(environment[key])
    ) {
      continue
    }
    if (key === 'ORCA_PRIVATE_PINNED_ACQUISITION' && environment[key] === '1') {
      continue
    }
    if (key === 'ELECTRON_RUN_AS_NODE' && environment[key] === '1') {
      continue
    }
    if (key === 'NODE_PATH' && environment[key] === '') {
      continue
    }
    if (key === 'ORCA_SHELL_PATH_PROBE' && environment[key] === '1') {
      continue
    }
    if (key === 'NODE_OPTIONS' && /^--max-old-space-size=\d+$/.test(environment[key])) {
      continue
    }
    if (
      ['ORCA_LOCAL_BUILD_VERSION', 'ORCA_BUILD_COMMIT'].includes(key) &&
      /^[a-zA-Z0-9.-]+$/.test(environment[key])
    ) {
      continue
    }
    refuse(`unexpected environment key ${key}`)
  }
  return { ...selection, environment: expected }
}
function privateSocketScratchPrefix(environment = process.env, supplied) {
  const selection = readPrivateBuilderSelection(environment)
  if (!selection) {
    return supplied ?? '/tmp/oth-'
  }
  const prefix = join(selection.root, 's', 'oth-')
  if (supplied !== undefined && supplied !== prefix) {
    refuse('socket scratch outside selection')
  }
  if (!inside(selection.root, prefix)) {
    refuse('invalid scratch')
  }
  return prefix
}
function privateMacSigningOptions(environment = process.env) {
  // This builder's '-' identity still performs certificate discovery.
  return readPrivateBuilderSelection(environment) ? { identity: null } : {}
}
function privateSwiftArguments(environment = process.env) {
  const selection = readPrivateBuilderSelection(environment)
  if (!selection) {
    return []
  }
  if (selection.swiftSandbox !== 'inherited-seatbelt') {
    refuse('private Swift requires an explicit inherited isolation selection')
  }
  return ['--disable-sandbox', '--disable-keychain', '--disable-netrc']
}
function terminalHostChildEnvironment(environment, scratch) {
  const selection = readPrivateBuilderSelection(environment)
  const env = {
    ...environment,
    SHELL: '/bin/sh',
    ORCA_USER_DATA_PATH: selection ? environment.ORCA_USER_DATA_PATH : join(scratch, 'user-data')
  }
  delete env.ELECTRON_RUN_AS_NODE
  return env
}
module.exports = {
  createPrivateBuilderEnvironment,
  readPrivateBuilderSelection,
  privateSocketScratchPrefix,
  terminalHostChildEnvironment,
  privateMacSigningOptions,
  privateSwiftArguments
}
