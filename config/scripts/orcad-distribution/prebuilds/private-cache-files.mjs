import { constants } from 'node:fs'
import { lstat, realpath, open, mkdir, link } from 'node:fs/promises'
import { resolve, relative, dirname, join, isAbsolute } from 'node:path'
import { createHash } from 'node:crypto'

function owned(s) {
  return (!process.getuid || s.uid === process.getuid()) && !(s.mode & 0o022)
}
function same(a, b) {
  return (
    a.ino === b.ino &&
    a.dev === b.dev &&
    a.size === b.size &&
    a.mtimeMs === b.mtimeMs &&
    a.ctimeMs === b.ctimeMs
  )
}
export async function requirePrivateCachePath(root, destination, createParents = false) {
  if (resolve(root) !== root || resolve(destination) !== destination) {
    throw new Error('Noncanonical private cache path')
  }
  const rel = relative(root, destination)
  if (!rel || rel.startsWith('..') || isAbsolute(rel)) {
    throw new Error('Private cache path outside root')
  }
  const rootStat = await lstat(root)
  if (
    !rootStat.isDirectory() ||
    !owned(rootStat) ||
    rootStat.mode & 0o077 ||
    (await realpath(root)) !== root
  ) {
    throw new Error('Unowned or aliased cache root')
  }
  let current = root
  for (const part of relative(root, dirname(destination)).split(/[\\/]/).filter(Boolean)) {
    current = join(current, part)
    let s
    try {
      s = await lstat(current)
    } catch (error) {
      if (!createParents || error.code !== 'ENOENT') {
        throw error
      }
      await mkdir(current, { mode: 0o700 })
      s = await lstat(current)
    }
    if (!s.isDirectory() || !owned(s) || (await realpath(current)) !== current) {
      throw new Error('Linked or invalid cache parent')
    }
  }
}
export async function privateCacheFileIdentity(
  root,
  file,
  maxBytes,
  { allowMissing = false, onRead = () => {} } = {}
) {
  await requirePrivateCachePath(root, file)
  let before
  try {
    before = await lstat(file)
  } catch (error) {
    if (allowMissing && error.code === 'ENOENT') {
      return undefined
    }
    throw error
  }
  if (!before.isFile() || !owned(before) || before.nlink !== 1 || before.size > maxBytes) {
    throw new Error('Unowned, linked or oversized private cache file')
  }
  const handle = await open(file, constants.O_RDONLY | (constants.O_NOFOLLOW ?? 0))
  try {
    if (!same(before, await handle.stat())) {
      throw new Error('Private cache identity changed before read')
    }
    await requirePrivateCachePath(root, file)
    const hash = createHash('sha256')
    const buffer = Buffer.alloc(65536)
    let total = 0
    while (true) {
      onRead()
      const { bytesRead } = await handle.read(
        buffer,
        0,
        Math.min(buffer.length, maxBytes - total + 1),
        total
      )
      if (!bytesRead) {
        break
      }
      total += bytesRead
      if (total > maxBytes) {
        throw new Error('Private cache grew beyond bound')
      }
      hash.update(buffer.subarray(0, bytesRead))
    }
    if (
      total !== before.size ||
      !same(before, await handle.stat()) ||
      !same(before, await lstat(file))
    ) {
      throw new Error('Private cache identity changed during read')
    }
    return { sha256: hash.digest('hex'), size: total, mode: before.mode, stat: before }
  } finally {
    await handle.close()
  }
}
export async function acceptPrivatePinnedFile(root, source, destination, sha256, expectedBytes) {
  const identity = await privateCacheFileIdentity(root, source, expectedBytes)
  if (identity.size !== expectedBytes || identity.sha256 !== sha256) {
    throw new Error('Private pinned file checksum or size mismatch')
  }
  await requirePrivateCachePath(root, destination, true)
  try {
    await link(source, destination)
  } catch (error) {
    if (
      error.code !== 'EEXIST' ||
      (await privateCacheFileIdentity(root, destination, expectedBytes)).sha256 !== sha256
    ) {
      throw error
    }
  }
  return destination
}
export async function chmodPrivatePinnedExecutable(root, file, sha256, bytes) {
  const identity = await privateCacheFileIdentity(root, file, bytes)
  if (identity.sha256 !== sha256 || identity.size !== bytes) {
    throw new Error('Private executable identity mismatch')
  }
  const before = await lstat(file)
  const handle = await open(file, constants.O_RDONLY | (constants.O_NOFOLLOW ?? 0))
  try {
    if (!same(identity.stat, before) || !same(before, await handle.stat())) {
      throw new Error('Private executable changed before chmod')
    }
    await requirePrivateCachePath(root, file)
    await handle.chmod(0o755)
  } finally {
    await handle.close()
  }
}
