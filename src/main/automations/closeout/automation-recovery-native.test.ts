import { expect, it, vi } from 'vitest'
import { B } from '../../runtime/agent-session/lifecycle/structured-agent-session-tab-authority.test-support'
import { nativeCloseoutFixture, C } from './automation-native-closeout.test-fixture'
import { readAutomationCloseoutJournal } from './automation-closeout-journal'
import { receiptFixture } from './automation-closeout.test-fixture'
import { agentJournalItemKey } from '../../../shared/agent-session/journal/agent-session-journal-item-key'

it('preserves a concurrent delivery error while receipt metadata commits', async () => {
  const rig = await nativeCloseoutFixture()
  await rig.finish()
  const { journal } = await rig.host.conversation(C)
  const itemId = agentJournalItemKey({
    provider: 'orca',
    clientMessageId: `automation-closeout:${rig.runId}`
  })
  let changed = false
  const unobserve = journal.observeCommits((commit) => {
    if (!changed && commit.items.some((item) => item.itemId === itemId)) {
      changed = true
      rig.profile.updateAutomationRun({
        runId: rig.runId,
        status: 'completed',
        error: 'Delivery return failed during commit'
      })
    }
  })
  try {
    await rig.receipt()
    expect(changed).toBe(true)
    expect(rig.current().error).toBe('Delivery return failed during commit')
    await rig.finalize()
    expect(rig.current().closeout?.reason).toBe('return-failed')
    expect(rig.stop).toHaveBeenCalledTimes(0)
  } finally {
    unobserve()
  }
})

it('reopens a previously retired run if its native business verdict later fails', async () => {
  const rig = await nativeCloseoutFixture()
  await rig.receipt()
  await rig.finish()
  await rig.finalize()
  rig.profile.updateAutomationRun({
    runId: rig.runId,
    status: 'completed',
    error: 'Late delivery failure'
  })
  await rig.finalize()
  expect(rig.current().closeout?.reason).toBe('return-failed')
  expect(rig.host.getSessionTabId(C)).not.toBeNull()
  expect(rig.stop).toHaveBeenCalledTimes(1)
})

it('recovers a receipt committed before its profile projection and refuses a changed retry', async () => {
  const rig = await nativeCloseoutFixture()
  const update = rig.profile.updateAutomationRun.bind(rig.profile)
  const projection = vi.spyOn(rig.profile, 'updateAutomationRun').mockImplementationOnce(() => {
    throw new Error('crash before projection')
  })
  await expect(rig.receipt()).rejects.toThrow('crash before projection')
  projection.mockImplementation(update)
  expect(
    (await readAutomationCloseoutJournal(rig.host, rig.current()))?.receipt?.body.receiptId
  ).toBe('business-receipt-1')
  await expect(
    rig.owner.register(C, { ...receiptFixture(), summary: 'Changed' }, rig.proof())
  ).rejects.toThrow('different receipt')
  await rig.receipt()
  await rig.finish()
  await rig.finalize()
  expect(rig.current().closeout?.state).toBe('closed')
})

it('does not duplicate Home return after a crash between Home readback and closeout commit', async () => {
  const rig = await nativeCloseoutFixture()
  await rig.receipt()
  await rig.finish()
  const write = rig.owner.write.bind(rig.owner)
  let crashed = false
  vi.spyOn(rig.owner, 'write').mockImplementation(async (id, closeout) => {
    if (closeout.homeReturn && !crashed) {
      crashed = true
      throw new Error('crash after Home')
    }
    return write(id, closeout)
  })
  await rig.finalize()
  expect(rig.current().closeout?.reason).toBe('return-failed')
  const home = (await rig.host.conversation(B)).journal
  const cursor = home.cursor()
  await rig.finalize()
  expect(rig.current().closeout?.state).toBe('closed')
  expect(home.cursor()).toEqual(cursor)
  expect(rig.stop).toHaveBeenCalledTimes(1)
})

it.each(['intent', 'stopped', 'retired'] as const)(
  'restores visible pending custody after restart at the %s commit boundary without another Stop',
  async (boundary) => {
    const rig = await nativeCloseoutFixture()
    await rig.receipt()
    await rig.finish()
    const write = rig.owner.write.bind(rig.owner)
    let crashed = false
    vi.spyOn(rig.owner, 'write').mockImplementation(async (id, closeout) => {
      await write(id, closeout)
      if (!crashed && closeout.close?.phase === boundary) {
        crashed = true
        throw new Error(`crash after ${boundary}`)
      }
    })
    await expect(rig.finalize()).rejects.toThrow(`crash after ${boundary}`)
    const stops = rig.stop.mock.calls.length
    rig.owner.recover()
    await vi.waitFor(() =>
      expect(rig.current().closeout?.revoked?.reason).toBe('host-restarted-without-input-lease')
    )
    await vi.waitFor(() => expect(rig.host.getSessionTabId(C)).not.toBeNull())
    await rig.finalize()
    expect(rig.current().closeout?.state).not.toBe('closed')
    expect(rig.stop).toHaveBeenCalledTimes(stops)
    expect(rig.host.getSessionTabId(B)).not.toBeNull()
  }
)

it('keeps a failed hide pending after owned provider settlement', async () => {
  const rig = await nativeCloseoutFixture()
  await rig.receipt()
  await rig.finish()
  const visibility = rig.host.setSessionTabVisibility.bind(rig.host)
  vi.spyOn(rig.host, 'setSessionTabVisibility')
    .mockRejectedValueOnce(new Error('hide failed'))
    .mockImplementation(visibility)
  await rig.finalize()
  expect(rig.current().closeout?.state).toBe('close-pending')
  expect(rig.current().closeout?.close?.phase).toBe('stopped')
  expect(rig.host.getSessionTabId(C)).not.toBeNull()
  expect(rig.stop).toHaveBeenCalledTimes(1)
  await rig.finalize()
  expect(rig.current().closeout?.state).toBe('closed')
  expect(rig.stop).toHaveBeenCalledTimes(1)
})

it.each(['no-receipt', 'failed-receipt', 'failed-turn', 'delivery-error', 'home-error'] as const)(
  'retains completed native sessions for %s',
  async (fault) => {
    const rig = await nativeCloseoutFixture()
    if (fault === 'failed-receipt') {
      await rig.owner.register(C, { ...receiptFixture(), outcome: 'failed' }, rig.proof())
    } else if (fault !== 'no-receipt') {
      await rig.receipt()
    }
    await rig.finish({
      outcome: fault === 'failed-turn' ? 'failure' : 'success',
      error: fault === 'delivery-error' ? 'Delivery failed' : undefined
    })
    if (fault === 'home-error') {
      vi.spyOn((await rig.host.conversation(B)).journal, 'appendItem').mockRejectedValueOnce(
        new Error('Home unavailable')
      )
    }
    await rig.finalize()
    expect(rig.current().status).toBe('completed')
    expect(rig.current().closeout?.state).toBe('retained')
    expect(rig.stop).toHaveBeenCalledTimes(0)
    expect(rig.host.getSessionTabId(C)).not.toBeNull()
  }
)
