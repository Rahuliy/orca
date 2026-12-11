import { mkdtemp, open, rm } from 'node:fs/promises'
import { join } from 'node:path'
import {
  requirePrivateCachePath,
  privateCacheFileIdentity,
  acceptPrivatePinnedFile
} from './private-cache-files.mjs'

export const PRIVATE_ARCHIVE_BYTE_CAP = 64 * 1024 * 1024

export async function acquirePrivatePinnedArchive(
  { url, destination, sha256, cacheRoot, maxBytes = PRIVATE_ARCHIVE_BYTE_CAP, attempts = 1 },
  { fetchResponse = globalThis.fetch, openFile = open } = {}
) {
  if (
    attempts !== 1 ||
    !Number.isSafeInteger(maxBytes) ||
    maxBytes < 1 ||
    maxBytes > PRIVATE_ARCHIVE_BYTE_CAP ||
    !/^[a-f0-9]{64}$/.test(sha256)
  ) {
    throw new Error('Invalid private acquisition bound; exactly one attempt is allowed')
  }
  const parsed = new URL(url)
  if (parsed.protocol !== 'https:' || parsed.username || parsed.password || parsed.hash) {
    throw new Error('Invalid approved private acquisition URL')
  }
  await requirePrivateCachePath(cacheRoot, destination)
  const existing = await privateCacheFileIdentity(cacheRoot, destination, maxBytes, {
    allowMissing: true
  })
  if (existing) {
    if (existing.sha256 === sha256) {
      return destination
    }
    throw new Error('Existing private cache file is unverified; hold without replacement')
  }
  let temporary
  let handle
  let written = 0
  const abort = new AbortController()
  try {
    const response = await fetchResponse(url, {
      redirect: 'error',
      signal: AbortSignal.any([abort.signal, AbortSignal.timeout(600_000)])
    })
    if (response.status !== 200 || response.redirected || response.url !== url || !response.body) {
      throw new Error('Private acquisition status or redirect refused')
    }
    const length = response.headers.get('content-length')
    const declared = length === null ? null : Number(length)
    if (
      length !== null &&
      (!/^\d+$/.test(length) || !Number.isSafeInteger(declared) || declared > maxBytes)
    ) {
      throw new Error('Declared private acquisition length exceeds bound')
    }
    const encoding = response.headers.get('content-encoding')
    if (encoding && encoding !== 'identity') {
      throw new Error('Unexpected private acquisition encoding')
    }
    temporary = await mkdtemp(join(cacheRoot, '.download-'))
    const partial = join(temporary, 'archive')
    handle = await openFile(partial, 'wx', 0o600)
    for await (const chunk of response.body) {
      const bytes = Buffer.from(chunk)
      if (bytes.length > maxBytes - written) {
        throw new Error('Streamed private acquisition exceeds bound before write')
      }
      await handle.writeFile(bytes)
      written += bytes.length
    }
    await handle.close()
    handle = undefined
    if (!written || (declared !== null && declared !== written)) {
      throw new Error('Short or mismatched private acquisition length')
    }
    const identity = await privateCacheFileIdentity(cacheRoot, partial, maxBytes)
    if (identity.sha256 !== sha256) {
      throw new Error('Private archive checksum mismatch')
    }
    await acceptPrivatePinnedFile(cacheRoot, partial, destination, sha256, written)
    return destination
  } catch (error) {
    error.privateAcquisition = { writtenBytes: written, accepted: false, attempts: 1 }
    throw error
  } finally {
    abort.abort()
    await handle?.close().catch(() => {})
    if (temporary) {
      await rm(temporary, { recursive: true, force: true })
    }
  }
}
export async function extractPrivatePinnedExecutable({
  archive,
  cacheRoot,
  member,
  sha256,
  bytes,
  extract
}) {
  const destination = join(cacheRoot, member)
  if (member.startsWith('/') || member.split(/[\\/]/).includes('..')) {
    throw new Error('Invalid pinned archive member')
  }
  const work = await mkdtemp(join(cacheRoot, '.extract-'))
  try {
    await extract(archive, work, member)
    const source = join(work, member)
    return await acceptPrivatePinnedFile(cacheRoot, source, destination, sha256, bytes)
  } finally {
    await rm(work, { recursive: true, force: true })
  }
}
