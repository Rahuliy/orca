import { privateCacheFileIdentity, chmodPrivatePinnedExecutable } from './private-cache-files.mjs'
import privateBuilder from '../../desktop-distribution/macos/private-builder-environment.cjs'
import {
  acquirePrivatePinnedArchive,
  extractPrivatePinnedExecutable
} from './private-pinned-acquisition.mjs'
// Hash-verified downloads of the pinned Node's build inputs (headers, node.lib) and executable.
import { chmodSync, copyFileSync, existsSync, mkdirSync, rmSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import {
  NODE_RUNTIME_PIN,
  isWindowsServerTarget,
  nodeRuntimeAsset,
  nodeRuntimeExecutablePath,
  nodeRuntimeHeadersUrl,
  nodeRuntimeReleaseUrl
} from '../../../../src/shared/node-runtime/node-runtime-pin.ts'
import { isDirectInvocation } from '../../tool-invocation/script-entry-detection.mjs'
import {
  download,
  extract,
  sha256File
} from '../../node-runtime/archive-identity/update-node-runtime-pin.mjs'

const ROOT = resolve(import.meta.dirname, '../../..', '..')

export function pinnedNodeCacheDir(env = process.env) {
  return env.ORCA_NODE_RUNTIME_CACHE_DIR || join(ROOT, 'out', 'node-runtime-cache')
}

export async function copyPinnedNodeExecutable(source, destination, sha256) {
  try {
    if ((await sha256File(source)) !== sha256) {
      return false
    }
  } catch {
    return false
  }
  mkdirSync(dirname(destination), { recursive: true })
  copyFileSync(source, destination)
  if ((await sha256File(destination)) !== sha256) {
    rmSync(destination, { force: true })
    throw new Error(`Node executable changed while copying ${source}`)
  }
  if (process.platform !== 'win32') {
    chmodSync(destination, 0o755)
  }
  return true
}

/** Reuses a cached file only when it still hashes to the pin; anything else is re-fetched. */
export async function fetchPinnedFile({ url, destination, sha256, environment = process.env }) {
  if (privateBuilder.readPrivateBuilderSelection(environment)) {
    throw new Error(
      'Private generic acquisition is unselected; only the pinned Mac executable archive is admitted'
    )
  }
  if (existsSync(destination) && (await sha256File(destination)) === sha256) {
    return destination
  }
  mkdirSync(join(destination, '..'), { recursive: true })
  const partial = `${destination}.partial-${process.pid}`
  await download(url, partial)
  const actual = await sha256File(partial)
  if (actual !== sha256) {
    rmSync(partial, { force: true })
    throw new Error(`${url} hashed ${actual}, but the Node runtime pin expects ${sha256}`)
  }
  rmSync(destination, { force: true })
  copyFileSync(partial, destination)
  rmSync(partial, { force: true })
  return destination
}

// Keep --nodedir per target: Windows links architecture-specific Release/node.lib absent from the headers tarball.
export async function preparePinnedNodeDir({
  target,
  workDir,
  cacheDir = pinnedNodeCacheDir(),
  environment = process.env
}) {
  if (privateBuilder.readPrivateBuilderSelection(environment)) {
    throw new Error(
      'Private headers/prebuild acquisition is unselected; preparation is a separate step'
    )
  }
  const { version, headers } = NODE_RUNTIME_PIN
  const tarball = await fetchPinnedFile({
    url: nodeRuntimeHeadersUrl(),
    destination: join(cacheDir, headers.file),
    sha256: headers.sha256
  })
  rmSync(workDir, { recursive: true, force: true })
  extract(tarball, workDir, `node-v${version}/include`)
  const nodeDir = join(workDir, `node-v${version}`)
  if (isWindowsServerTarget(target)) {
    const lib = NODE_RUNTIME_PIN.windowsImportLibs[target]
    const cached = await fetchPinnedFile({
      url: nodeRuntimeReleaseUrl('official', lib.file, version),
      destination: join(cacheDir, `node-v${version}-${lib.file.replace('/', '-')}`),
      sha256: lib.sha256
    })
    mkdirSync(join(nodeDir, 'Release'), { recursive: true })
    copyFileSync(cached, join(nodeDir, 'Release', 'node.lib'))
  }
  return nodeDir
}

/** The pinned `node` for a default or compat `target`, verified against both hashes. */
export async function ensurePinnedNodeExecutable(
  { target, cacheDir = pinnedNodeCacheDir() },
  { environment = process.env } = {}
) {
  const asset = nodeRuntimeAsset(target)
  if (!asset) {
    throw new Error(`The Node runtime pin has no asset for ${target}`)
  }
  const selection = privateBuilder.readPrivateBuilderSelection(environment)
  if (selection) {
    if (
      target !== 'darwin-arm64' ||
      cacheDir !== selection.environment.ORCA_NODE_RUNTIME_CACHE_DIR
    ) {
      throw new Error('Private Node acquisition target/cache mismatch')
    }
    const member = nodeRuntimeExecutablePath(target, asset.archive)
    const executable = join(cacheDir, member)
    let existing
    try {
      existing = await privateCacheFileIdentity(cacheDir, executable, asset.executableSize, {
        allowMissing: true
      })
    } catch (error) {
      if (error.code !== 'ENOENT') {
        throw error
      }
    }
    if (existing?.sha256 === asset.executableSha256 && existing.mode & 0o111) {
      return executable
    }
    if (environment.ORCA_PRIVATE_PINNED_ACQUISITION !== '1') {
      throw new Error(
        'Private pinned Node is not prepared; acquisition is a separate explicit step'
      )
    }
    const archive = await acquirePrivatePinnedArchive({
      url: nodeRuntimeReleaseUrl(asset.source, asset.archive),
      destination: join(cacheDir, asset.archive),
      sha256: asset.archiveSha256,
      cacheRoot: cacheDir
    })
    const accepted = await extractPrivatePinnedExecutable({
      archive,
      cacheRoot: cacheDir,
      member,
      sha256: asset.executableSha256,
      bytes: asset.executableSize,
      extract
    })
    await chmodPrivatePinnedExecutable(
      cacheDir,
      accepted,
      asset.executableSha256,
      asset.executableSize
    )
    return accepted
  }
  const member = nodeRuntimeExecutablePath(target, asset.archive)
  const executable = join(cacheDir, member)
  if (existsSync(executable) && (await sha256File(executable)) === asset.executableSha256) {
    return executable
  }
  // setup-node often already supplies these exact bytes; version equality alone is insufficient.
  if (await copyPinnedNodeExecutable(process.execPath, executable, asset.executableSha256)) {
    return executable
  }
  const archive = await fetchPinnedFile({
    url: nodeRuntimeReleaseUrl(asset.source, asset.archive),
    destination: join(cacheDir, asset.archive),
    sha256: asset.archiveSha256
  })
  extract(archive, cacheDir, member)
  const actual = await sha256File(executable)
  if (actual !== asset.executableSha256) {
    throw new Error(`${member} hashed ${actual}, but the pin expects ${asset.executableSha256}`)
  }
  if (process.platform !== 'win32') {
    chmodSync(executable, 0o755)
  }
  return executable
}

// Usage: node config/scripts/pinned-node-downloads.mjs <target>... — warms the cache before packaging.
if (isDirectInvocation(import.meta.url, process.argv[1])) {
  for (const target of process.argv.slice(2)) {
    console.log(await ensurePinnedNodeExecutable({ target }))
  }
}
