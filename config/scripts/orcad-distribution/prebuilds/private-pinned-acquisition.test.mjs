import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  mkdtemp,
  readFile,
  readdir,
  rm,
  mkdir,
  symlink,
  writeFile,
  open,
  link,
  stat
} from 'node:fs/promises'
import { realpathSync } from 'node:fs'
import { join } from 'node:path'
import { createHash } from 'node:crypto'
import { createRequire } from 'node:module'
import { tmpdir } from 'node:os'
import {
  acquirePrivatePinnedArchive,
  extractPrivatePinnedExecutable
} from './private-pinned-acquisition.mjs'
import { privateCacheFileIdentity, chmodPrivatePinnedExecutable } from './private-cache-files.mjs'
import {
  ensurePinnedNodeExecutable,
  preparePinnedNodeDir,
  fetchPinnedFile
} from './pinned-node-downloads.mjs'
import { download } from '../../node-runtime/archive-identity/update-node-runtime-pin.mjs'
const require = createRequire(import.meta.url)
const {
  createPrivateBuilderEnvironment
} = require('../../desktop-distribution/macos/private-builder-environment.cjs')
const roots = []
const hash = (b) => createHash('sha256').update(b).digest('hex')
const url = 'https://example.invalid/approved-synthetic-archive'
async function fixture() {
  const root = realpathSync(await mkdtemp(join(tmpdir(), 'ppa-')))
  roots.push(root)
  return root
}
function response(
  chunks,
  { length = null, status = 200, redirected = false, responseUrl = url, error = false } = {}
) {
  return {
    status,
    redirected,
    url: responseUrl,
    headers: { get: (key) => (key === 'content-length' ? length : null) },
    body: (async function* () {
      for (const value of chunks) {
        yield Buffer.from(value)
      }
      if (error) {
        throw new Error('synthetic stream failure')
      }
    })()
  }
}
afterEach(async () => {
  vi.unstubAllGlobals()
  for (const root of roots.splice(0)) {
    await rm(root, { recursive: true, force: true })
  }
})
describe('bounded private acquisition and cache identities', () => {
  it('accepts the actual top-level archive/nested executable layout atomically without downloaded execution', async () => {
    const root = await fixture(),
      destination = join(root, 'node-v24.22.3-darwin-arm64.tar.gz'),
      body = Buffer.from('synthetic archive')
    const fetchResponse = vi.fn(async () => response([body], { length: String(body.length) }))
    expect(
      await acquirePrivatePinnedArchive(
        { url, destination, sha256: hash(body), cacheRoot: root },
        { fetchResponse }
      )
    ).toBe(destination)
    expect(fetchResponse).toHaveBeenCalledWith(url, expect.objectContaining({ redirect: 'error' }))
    const executable = Buffer.from('synthetic executable'),
      member = 'node-v24.22.3-darwin-arm64/bin/node'
    const extract = vi.fn(async (_archive, work, file) => {
      const path = join(work, file)
      await mkdir(join(work, 'node-v24.22.3-darwin-arm64/bin'), { recursive: true })
      await writeFile(path, executable, { mode: 0o600 })
    })
    const accepted = await extractPrivatePinnedExecutable({
      archive: destination,
      cacheRoot: root,
      member,
      sha256: hash(executable),
      bytes: executable.length,
      extract
    })
    await chmodPrivatePinnedExecutable(root, accepted, hash(executable), executable.length)
    expect(await readFile(accepted)).toEqual(executable)
    expect((await readdir(root)).some((name) => name.startsWith('.'))).toBe(false)
    expect(
      await acquirePrivatePinnedArchive(
        { url, destination, sha256: hash(body), cacheRoot: root },
        { fetchResponse }
      )
    ).toBe(destination)
    expect(fetchResponse).toHaveBeenCalledTimes(1)
  })
  it.each([
    'declared-overrun',
    'unknown-overrun',
    'short',
    'checksum',
    'redirect',
    'redirected',
    'wrong-url',
    'stream-error',
    'retry'
  ])('holds %s with no verified cache and at most one fetch', async (kind) => {
    const root = await fixture(),
      destination = join(root, 'archive')
    let reply = response(['ab', 'cd'], { length: '4' })
    if (kind === 'declared-overrun') {
      reply = response(['never'], { length: '100' })
    }
    if (kind === 'unknown-overrun') {
      reply = response(['ab', 'cdef'])
    }
    if (kind === 'short') {
      reply = response(['ab'], { length: '4' })
    }
    if (kind === 'checksum') {
      reply = response(['wxyz'])
    }
    if (kind === 'redirect') {
      reply = response([], { status: 302 })
    }
    if (kind === 'redirected') {
      reply = response(['abcd'], { redirected: true })
    }
    if (kind === 'wrong-url') {
      reply = response(['abcd'], { responseUrl: 'https://example.invalid/elsewhere' })
    }
    if (kind === 'stream-error') {
      reply = response(['ab'], { error: true })
    }
    const fetchResponse = vi.fn(async () => reply),
      writes = []
    const openFile = async (...args) => {
      const f = await open(...args)
      return {
        writeFile: async (bytes) => {
          writes.push(bytes.length)
          await f.writeFile(bytes)
        },
        close: () => f.close()
      }
    }
    await expect(
      acquirePrivatePinnedArchive(
        {
          url,
          destination,
          sha256: hash('abcd'),
          cacheRoot: root,
          maxBytes: 4,
          attempts: kind === 'retry' ? 2 : 1
        },
        { fetchResponse, openFile }
      )
    ).rejects.toThrow()
    expect(fetchResponse.mock.calls.length).toBe(kind === 'retry' ? 0 : 1)
    expect(writes.reduce((a, b) => a + b, 0)).toBeLessThanOrEqual(4)
    if (kind === 'declared-overrun') {
      expect(writes).toEqual([])
    }
    if (kind === 'unknown-overrun') {
      expect(writes).toEqual([2])
    }
    expect(await readdir(root)).toEqual([])
  })
  it('holds partial write failures and extraction checksum failures without publishing executable', async () => {
    const root = await fixture(),
      destination = join(root, 'archive'),
      fetchResponse = async () => response(['ab'])
    await expect(
      acquirePrivatePinnedArchive(
        { url, destination, sha256: hash('ab'), cacheRoot: root },
        {
          fetchResponse,
          openFile: async (...args) => {
            const f = await open(...args)
            return {
              writeFile: async (bytes) => {
                await f.writeFile(bytes.subarray(0, 1))
                throw new Error('synthetic short write')
              },
              close: () => f.close()
            }
          }
        }
      )
    ).rejects.toThrow(/short write/)
    expect(await readdir(root)).toEqual([])
    await expect(
      extractPrivatePinnedExecutable({
        archive: 'synthetic',
        cacheRoot: root,
        member: 'bin/node',
        sha256: hash('good'),
        bytes: 3,
        extract: async (_archive, work) => {
          await mkdir(join(work, 'bin'))
          await writeFile(join(work, 'bin/node'), 'bad')
        }
      })
    ).rejects.toThrow(/checksum|size/)
    expect(await readdir(root)).toEqual([])
  })
  it.each(['symlink', 'hardlink', 'parent-link', 'parent-file', 'outside', 'sibling-prefix'])(
    'refuses %s cache targets before content reads or fetch/chmod',
    async (kind) => {
      const root = await fixture(),
        foreign = await fixture(),
        body = join(foreign, 'bytes')
      await writeFile(body, 'foreign')
      let destination = join(root, 'archive')
      if (kind === 'symlink') {
        await symlink(body, destination)
      }
      if (kind === 'hardlink') {
        await link(body, destination)
      }
      if (kind === 'parent-link') {
        await symlink(foreign, join(root, 'parent'))
        destination = join(root, 'parent/bytes')
      }
      if (kind === 'parent-file') {
        await writeFile(join(root, 'parent'), 'x')
        destination = join(root, 'parent/bytes')
      }
      if (kind === 'outside') {
        destination = body
      }
      if (kind === 'sibling-prefix') {
        destination = `${root}-else/bytes`
      }
      const beforeMode = (await stat(body)).mode
      const onRead = vi.fn(),
        fetchResponse = vi.fn()
      await expect(privateCacheFileIdentity(root, destination, 100, { onRead })).rejects.toThrow()
      await expect(
        acquirePrivatePinnedArchive(
          { url, destination, sha256: hash('foreign'), cacheRoot: root },
          { fetchResponse }
        )
      ).rejects.toThrow()
      await expect(
        chmodPrivatePinnedExecutable(root, destination, hash('foreign'), 7)
      ).rejects.toThrow()
      expect(onRead).not.toHaveBeenCalled()
      expect(fetchResponse).not.toHaveBeenCalled()
      expect(await readFile(body, 'utf8')).toBe('foreign')
      expect((await stat(body)).mode).toBe(beforeMode)
    }
  )
  it.each(['symlink', 'hardlink'])(
    'rejects %s executable before the actual private Node fast path hashes or chmods it',
    async (kind) => {
      const root = await fixture(),
        env = createPrivateBuilderEnvironment({ root: join(root, 'b'), pathEntries: ['/usr/bin'] })
      const cache = env.ORCA_NODE_RUNTIME_CACHE_DIR,
        dir = join(cache, 'node-v24.22.3-darwin-arm64/bin')
      await mkdir(dir, { recursive: true })
      const foreign = join(root, 'foreign')
      await writeFile(foreign, 'foreign')
      const beforeMode = (await stat(foreign)).mode
      await (kind === 'symlink' ? symlink : link)(foreign, join(dir, 'node'))
      await expect(
        ensurePinnedNodeExecutable(
          { target: 'darwin-arm64', cacheDir: cache },
          { environment: env }
        )
      ).rejects.toThrow(/linked|Unowned/)
      expect(await readFile(foreign, 'utf8')).toBe('foreign')
      expect((await stat(foreign)).mode).toBe(beforeMode)
    }
  )
  it('refuses private acquisition without selection before the normal downloader can run', async () => {
    const fetchFake = vi.fn()
    vi.stubGlobal('fetch', fetchFake)
    await expect(
      ensurePinnedNodeExecutable(
        { target: 'darwin-arm64' },
        { environment: { ORCA_PRIVATE_PINNED_ACQUISITION: '1' } }
      )
    ).rejects.toThrow(/missing selection/)
    expect(fetchFake).not.toHaveBeenCalled()
  })
  it('refuses unselected private headers/prebuild and generic acquisition before workdir/cache/download effects', async () => {
    const root = await fixture()
    const env = createPrivateBuilderEnvironment({
      root: join(root, 'b'),
      pathEntries: ['/usr/bin']
    })
    const workDir = join(root, 'uncreated-work'),
      destination = join(env.ORCA_NODE_RUNTIME_CACHE_DIR, 'unselected')
    const before = await readdir(root),
      cacheBefore = await readdir(env.ORCA_NODE_RUNTIME_CACHE_DIR)
    const fetchFake = vi.fn()
    vi.stubGlobal('fetch', fetchFake)
    await expect(
      preparePinnedNodeDir({
        target: 'darwin-arm64',
        workDir,
        cacheDir: env.ORCA_NODE_RUNTIME_CACHE_DIR,
        environment: env
      })
    ).rejects.toThrow(/headers\/prebuild acquisition is unselected/)
    await expect(
      fetchPinnedFile({ url, destination, sha256: hash('synthetic'), environment: env })
    ).rejects.toThrow(/generic acquisition is unselected/)
    expect(fetchFake).not.toHaveBeenCalled()
    expect(await readdir(root)).toEqual(before)
    expect(await readdir(env.ORCA_NODE_RUNTIME_CACHE_DIR)).toEqual(cacheBefore)
  })
  it('keeps the ordinary downloader redirect/retry policy with fake responses only', async () => {
    const root = await fixture()
    const fetchFake = vi.fn(async () => new Response('synthetic ordinary bytes', { status: 200 }))
    vi.stubGlobal('fetch', fetchFake)
    await download(url, join(root, 'ordinary'))
    expect(fetchFake.mock.calls[0][1].redirect).toBe('follow')
    fetchFake.mockImplementation(async () => new Response('unavailable', { status: 500 }))
    await expect(download(url, join(root, 'failure'))).rejects.toThrow(/3 attempt/)
    expect(fetchFake).toHaveBeenCalledTimes(4)
  })
})
