import { open, realpath } from 'node:fs/promises'
import { constants } from 'node:fs'
import { relative, isAbsolute, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

/** First-release artifact reads stay inside the actual launch directory, with no network credentials. */
export async function readAutomationReceiptArtifact(
  uri: string,
  launchDirectory: string
): Promise<Uint8Array> {
  if (!launchDirectory || !isAbsolute(launchDirectory)) {
    throw new Error('The native artifact launch directory is unavailable.')
  }
  const url = new URL(uri)
  if (url.protocol !== 'file:') {
    throw new Error('Receipt artifacts must be local file URLs.')
  }
  const [root, path] = await Promise.all([realpath(launchDirectory), realpath(fileURLToPath(url))])
  const within = relative(root, path)
  if (!within || within === '..' || within.startsWith(`..${sep}`) || isAbsolute(within)) {
    throw new Error('Receipt artifact is outside the native launch directory.')
  }
  const handle = await open(path, constants.O_RDONLY | (constants.O_NOFOLLOW ?? 0))
  try {
    const metadata = await handle.stat()
    if (!metadata.isFile() || metadata.size > 64 * 1024 * 1024) {
      throw new Error('Receipt artifact is not a bounded regular file.')
    }
    const bytes = Buffer.alloc(metadata.size + 1)
    let size = 0
    while (size < bytes.length) {
      const read = await handle.read(bytes, size, bytes.length - size, size)
      if (read.bytesRead === 0) {
        break
      }
      size += read.bytesRead
    }
    const after = await handle.stat()
    if (size !== metadata.size || after.size !== size || after.mtimeMs !== metadata.mtimeMs) {
      throw new Error('Receipt artifact changed during verification.')
    }
    return bytes.subarray(0, size)
  } finally {
    await handle.close()
  }
}
