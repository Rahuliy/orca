import { open, mkdir } from 'node:fs/promises'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { nativeCloseoutFixture } from './automation-native-closeout.test-fixture'
import { receiptFixture } from './automation-closeout.test-fixture'

export async function resultFileFixture(
  mode: 'workspace-file' | 'bot' | 'workspace-session' | 'workspace-mailbox' = 'workspace-file'
) {
  const rig = await nativeCloseoutFixture(true, mode)
  const context = await rig.receiptContext()
  if (
    !context ||
    typeof context !== 'object' ||
    !('binding' in context) ||
    !('launchDirectory' in context) ||
    typeof context.launchDirectory !== 'string'
  ) {
    throw new Error('The registered native context route did not return a launch directory.')
  }
  const launch = context.launchDirectory
  await mkdir(launch, { recursive: true })
  const path = join(launch, `result-${rig.runId}.json`)
  const body = { ...receiptFixture(), completedAt: Date.now() }
  const bytes = JSON.stringify({ schemaVersion: 1, binding: context.binding, receipt: body })
  const file = await open(path, 'wx')
  try {
    await file.writeFile(bytes)
    await file.sync()
  } finally {
    await file.close()
  }
  const uri = pathToFileURL(path).href
  return { ...rig, path, uri, body, bytes, receipt: () => rig.register(body, undefined, uri) }
}
