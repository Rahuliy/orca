import { expect, it, vi } from 'vitest'
import { C, nativeCloseoutFixture } from './automation-native-closeout.test-fixture'
import { B } from '../../runtime/agent-session/lifecycle/structured-agent-session-tab-authority.test-support'

it.each(['turn-first', 'dispatch-first'] as const)(
  'reconciles committed native completion and dispatch in either order: %s',
  async (order) => {
    const rig = await nativeCloseoutFixture(true, 'workspace-session', false, {
      deferDispatch: order === 'turn-first'
    })
    await rig.receipt()
    vi.mocked(rig.owner.schedule).mockRestore()
    await rig.finish({ journalOnly: true })
    rig.owner.noteCommittedTurn(C)
    if (order === 'turn-first') {
      await rig.service.runInAutomationLane(rig.current().automationId, async () => {})
      expect(rig.current().status).toBe('dispatching')
      expect(rig.stop).toHaveBeenCalledTimes(0)
      await rig.service.markDispatchResult({ runId: rig.runId, status: 'dispatched' })
    }
    await vi.waitFor(() => expect(rig.current().closeout?.state).toBe('closed'))
    expect(rig.current().status).toBe('completed')
    expect(rig.current().closeout?.finalTurn?.outcome).toBe('success')
    expect(rig.host.getSessionTabId(C)).toBeNull()
    expect(rig.host.getSessionTabId(B)).not.toBeNull()
    expect(rig.stop).toHaveBeenCalledTimes(1)
    rig.owner.noteCommittedTurn(C)
    await rig.service.runInAutomationLane(rig.current().automationId, async () => {})
    expect(rig.stop).toHaveBeenCalledTimes(1)
  }
)

it('records a failed native final turn as failure and retains the exact source', async () => {
  const rig = await nativeCloseoutFixture(true, 'workspace-session')
  await rig.receipt()
  vi.mocked(rig.owner.schedule).mockRestore()
  await rig.finish({ journalOnly: true, outcome: 'failure' })
  rig.owner.noteCommittedTurn(C)
  await vi.waitFor(() => expect(rig.current().status).toBe('dispatch_failed'))
  expect(rig.current().closeout?.state).not.toBe('closed')
  expect(rig.host.getSessionTabId(C)).not.toBeNull()
  expect(rig.stop).toHaveBeenCalledTimes(0)
})

it('keeps bot completion behind its existing result-delivery authority', async () => {
  const rig = await nativeCloseoutFixture()
  await rig.receipt()
  vi.mocked(rig.owner.schedule).mockRestore()
  await rig.finish({ journalOnly: true })
  rig.owner.noteCommittedTurn(C)
  await rig.service.runInAutomationLane(rig.current().automationId, async () => {})
  expect(rig.current().status).toBe('dispatched')
  expect(rig.current().closeout?.state).not.toBe('closed')
  expect(rig.stop).toHaveBeenCalledTimes(0)
})
