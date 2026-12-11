import { createHash } from 'node:crypto'
import { readFile, writeFile, unlink } from 'node:fs/promises'
import { expect, it, vi } from 'vitest'
import { resultFileFixture } from './automation-result-file.test-fixture'
import { C } from './automation-native-closeout.test-fixture'
import {
  B,
  savedIds,
  physicalReload
} from '../../runtime/agent-session/lifecycle/structured-agent-session-tab-authority.test-support'
import { readAutomationCloseoutJournal } from './automation-closeout-journal'
import { AutomationService } from '../automation-service'
import { RuntimeAutomationCloseout } from './runtime-automation-closeout'

it.each(['bot', 'workspace-session', 'workspace-mailbox'] as const)(
  'verifies a bound original result for a fresh %s run and commits its existing Home return',
  async (mode) => {
    const rig = await resultFileFixture(mode)
    await rig.receipt()
    await rig.finish()
    await rig.finalize()
    expect(rig.current().closeout?.state).toBe('closed')
    expect(rig.current().closeout?.receipt?.resultFile?.uri).toBe(rig.uri)
    expect(rig.current().closeout?.homeReturn?.receiptSha256).toBe(
      rig.current().closeout?.receipt?.sha256
    )
    expect(rig.host.getSessionTabId(C)).toBeNull()
    expect(rig.host.getSessionTabId(B)).not.toBeNull()
    expect(rig.stop).toHaveBeenCalledTimes(1)
  }
)

it('retains a fresh bot when its verified original changes after the existing Home accepts it', async () => {
  const rig = await resultFileFixture('bot')
  await rig.receipt()
  await rig.finish()
  rig.afterRequest(async (phase) => {
    if (phase === 'prepare') {
      await writeFile(rig.path, `${rig.bytes} `)
    }
  })
  await rig.finalize()
  expect(rig.current().closeout?.homeReturn).toBeDefined()
  expect(rig.current().closeout?.reason).toBe('result-unavailable')
  expect(rig.host.getSessionTabId(C)).not.toBeNull()
  expect(rig.host.getSessionTabId(B)).not.toBeNull()
  expect(rig.stop).toHaveBeenCalledTimes(0)
})

it.each(['receipt-first', 'turn-first'] as const)(
  'retires only the fresh run after real original result readback and successful turn: %s',
  async (order) => {
    const rig = await resultFileFixture()
    const home = (await rig.host.conversation(B)).journal
    const cursor = home.cursor()
    if (order === 'turn-first') {
      await rig.finish()
    }
    expect(await rig.receipt()).toMatchObject({
      resultFile: {
        uri: rig.uri,
        size: Buffer.byteLength(rig.bytes),
        sha256: createHash('sha256').update(rig.bytes).digest('hex')
      }
    })
    if (order === 'receipt-first') {
      await rig.finalize()
      expect(rig.stop).toHaveBeenCalledTimes(0)
      await rig.finish()
    }
    await rig.finalize()
    const saved = await readAutomationCloseoutJournal(rig.host, rig.current())
    expect(saved?.state).toBe('closed')
    expect(saved?.receipt?.resultFile).toEqual({
      uri: rig.uri,
      size: Buffer.byteLength(rig.bytes),
      sha256: createHash('sha256').update(rig.bytes).digest('hex')
    })
    expect(saved?.receipt?.binding).toEqual(saved?.binding)
    expect(saved?.finalTurn?.promptMessageId).toBe(saved?.binding.promptMessageId)
    expect(saved?.finalTurn?.outcome).toBe('success')
    expect(saved?.homeReturn).toBeUndefined()
    expect(home.cursor()).toEqual(cursor)
    expect(rig.host.getSessionTabId(C)).toBeNull()
    expect(savedIds(rig)).toEqual([B])
    expect(await readFile(rig.path, 'utf8')).toBe(rig.bytes)
    expect(rig.stop).toHaveBeenCalledTimes(1)
    await rig.finalize()
    expect(rig.stop).toHaveBeenCalledTimes(1)
    const fresh = await physicalReload(rig)
    const service = new AutomationService(fresh.profile)
    const owner = new RuntimeAutomationCloseout(fresh.profile, fresh.runtime, service)
    fresh.runtime.automationCloseout = owner
    const close = vi.spyOn(fresh.host, 'close')
    owner.recover()
    await service.runInAutomationLane(saved!.binding.automationId, async () => {})
    expect(owner.read(rig.runId)?.closeout?.state).toBe('closed')
    expect(savedIds(fresh)).toEqual([B])
    expect(await fresh.host.journalReads(C)).toBeDefined()
    expect(close).toHaveBeenCalledTimes(0)
  }
)

it('refuses absent, mismatched and outside-root result files through registered ingress', async () => {
  const rig = await resultFileFixture()
  await expect(rig.register(rig.body)).rejects.toThrow('original durable receipt file')
  await expect(
    rig.register({ ...rig.body, summary: 'A different result' }, undefined, rig.uri)
  ).rejects.toThrow('does not match')
  await expect(rig.register(rig.body, undefined, 'file:///outside/result.json')).rejects.toThrow()
  await rig.finish()
  await rig.finalize()
  expect(rig.current().closeout?.reason).toBe('awaiting-receipt')
  expect(rig.stop).toHaveBeenCalledTimes(0)
  expect(rig.host.getSessionTabId(C)).not.toBeNull()
})

it('holds a failed receipt without pretending successful completion', async () => {
  const rig = await resultFileFixture()
  const failed = { ...rig.body, outcome: 'failed', summary: 'Work failed' }
  await writeFile(
    rig.path,
    JSON.stringify({ schemaVersion: 1, binding: rig.current().closeout!.binding, receipt: failed })
  )
  await rig.register(failed, undefined, rig.uri)
  await rig.finish()
  await rig.finalize()
  expect(rig.current().closeout?.reason).toBe('failed-receipt')
  expect(rig.stop).toHaveBeenCalledTimes(0)
})

it.each(['missing', 'changed'] as const)(
  'retains a %s original after registration, including before hide',
  async (change) => {
    const rig = await resultFileFixture()
    await rig.receipt()
    await rig.finish()
    rig.afterRequest(async (phase) => {
      if (phase === 'prepare') {
        await (change === 'missing' ? unlink(rig.path) : writeFile(rig.path, `${rig.bytes} `))
      }
    })
    await rig.finalize()
    expect(rig.current().closeout?.reason).toBe('result-unavailable')
    expect(rig.host.getSessionTabId(C)).not.toBeNull()
    expect(rig.stop).toHaveBeenCalledTimes(0)
  }
)

it('keeps unrelated automations unmarked and rechecks the selected policy off switch', async () => {
  const rig = await resultFileFixture()
  const selected = rig.profile
    .listAutomations()
    .find((entry) => entry.id === rig.current().automationId)!
  const { receiptClosePolicy, ...unselected } = selected
  expect(receiptClosePolicy?.returnTarget?.kind).toBe('receipt-file')
  const other = rig.profile.createAutomation({ ...unselected, name: 'Unselected automation' })
  const historical = rig.profile.createAutomationRun(other, rig.current().createdAt, 'manual')
  expect(historical.receiptCloseRequested).toBeUndefined()
  expect(historical.closeout).toBeUndefined()
  await rig.receipt()
  await rig.finish()
  rig.afterRequest(async (phase) => {
    if (phase === 'prepare') {
      // Disable is latched before waiting on the current automation lane.
      void rig.owner.configure(selected.id, false, () => {})
    }
  })
  await rig.finalize()
  await rig.service.runInAutomationLane(selected.id, async () => {})
  expect(rig.current().closeout?.reason).toBe('policy-disabled')
  expect(rig.stop).toHaveBeenCalledTimes(0)
  expect(rig.host.getSessionTabId(C)).not.toBeNull()
  expect(rig.owner.read(historical.id)?.closeout).toBeUndefined()
})

it('refuses an original from another run even when its business body is identical', async () => {
  const rig = await resultFileFixture()
  const original = JSON.parse(rig.bytes)
  await writeFile(
    rig.path,
    JSON.stringify({ ...original, binding: { ...original.binding, runId: 'previous-run' } })
  )
  await expect(rig.receipt()).rejects.toThrow('different native run or turn')
  await rig.finish()
  await rig.finalize()
  expect(rig.current().closeout?.reason).toBe('awaiting-receipt')
  expect(rig.stop).toHaveBeenCalledTimes(0)
})

it('rejects a matching envelope whose completion predates native creation', async () => {
  const rig = await resultFileFixture()
  const body = { ...rig.body, completedAt: 0 }
  await writeFile(
    rig.path,
    JSON.stringify({ schemaVersion: 1, binding: rig.current().closeout!.binding, receipt: body })
  )
  await expect(rig.register(body, undefined, rig.uri)).rejects.toThrow('predates this native run')
  expect(rig.current().closeout?.receipt).toBeUndefined()
  expect(rig.stop).toHaveBeenCalledTimes(0)
})
