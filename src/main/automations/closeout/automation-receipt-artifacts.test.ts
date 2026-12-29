import { expect, it } from 'vitest'
import { mkdtemp, writeFile, rm, symlink, mkdir } from 'node:fs/promises'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { pathToFileURL } from 'node:url'
import { readAutomationReceiptArtifact } from './automation-receipt-artifacts'

it('reads exact local artifact bytes and rejects unknown roots, network URLs and outside symlinks', async () => {
  const root = await mkdtemp(join(tmpdir(), 'orca-receipt-artifact-'))
  try {
    const launch = join(root, 'launch')
    await mkdir(launch)
    const inside = join(launch, 'result.txt'),
      outside = join(root, 'outside.txt')
    await writeFile(inside, 'Durable result')
    await writeFile(outside, 'Outside')
    expect(
      Buffer.from(
        await readAutomationReceiptArtifact(pathToFileURL(inside).href, launch)
      ).toString()
    ).toBe('Durable result')
    await expect(readAutomationReceiptArtifact(pathToFileURL(inside).href, '')).rejects.toThrow(
      'launch directory'
    )
    await expect(
      readAutomationReceiptArtifact('https://example.invalid/artifact', launch)
    ).rejects.toThrow('local file')
    await expect(
      readAutomationReceiptArtifact(pathToFileURL(outside).href, launch)
    ).rejects.toThrow('outside')
    if (process.platform !== 'win32') {
      const link = join(launch, 'escape')
      await symlink(outside, link)
      await expect(readAutomationReceiptArtifact(pathToFileURL(link).href, launch)).rejects.toThrow(
        'outside'
      )
    }
  } finally {
    await rm(root, { recursive: true, force: true })
  }
})
