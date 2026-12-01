import {
  getRuntimeDesktopSurface,
  setRuntimeDesktopSurface
} from '../../runtime/construction/runtime-desktop-surface'
import type {
  RendererReply,
  RendererRequest
} from '../../runtime/construction/runtime-desktop-surface'
import { expect, it, vi } from 'vitest'
import { nativeCloseoutFixture, C } from './automation-native-closeout.test-fixture'
import {
  B,
  physicalReload,
  savedIds
} from '../../runtime/agent-session/lifecycle/structured-agent-session-tab-authority.test-support'
import { readAutomationCloseoutJournal } from './automation-closeout-journal'
import { agentLaunchSurfaceFactory } from '../../runtime/rpc/methods/agent-launch/agent-launch-surfaces'

it.each(['workspace-session', 'workspace-mailbox'] as const)(
  'closes an actual fresh %s child with passive desktop custody and preserves the selected existing destination',
  async (mode) => {
    const rig = await nativeCloseoutFixture(true, mode)
    expect(rig.current().closeout?.binding.origin).toEqual({ kind: 'workspace' })
    expect(
      rig.profile.listAutomations().find((entry) => entry.id === rig.current().automationId)?.bot
    ).toBeUndefined()
    await rig.receipt()
    await rig.finalize()
    expect(rig.stop).toHaveBeenCalledTimes(0)
    await rig.finish()
    await rig.finalize()
    expect(rig.current().closeout?.state).toBe('closed')
    expect(rig.stop).toHaveBeenCalledTimes(1)
    expect(rig.host.getSessionTabId(C)).toBeNull()
    expect(rig.host.getSessionTabId(B)).not.toBeNull()
    expect(savedIds(rig)).toEqual([B])
    const source = await readAutomationCloseoutJournal(rig.host, rig.current())
    expect(source?.homeReturn?.destination.kind).toBe(
      mode === 'workspace-mailbox' ? 'run-mailbox' : 'structured'
    )
    if (rig.homeRun) {
      const db = rig.runtime.getOrchestrationDb()
      const message = db.getMessageById(`automation-result:${rig.runId}`)
      expect(message?.to_handle).toBe(`run:${rig.homeRun.id}`)
      expect(JSON.parse(message!.payload!).automationReceipt.binding.origin).toEqual({
        kind: 'workspace'
      })
      expect(rig.runtime.getLiveTerminalPaneKey('fixture-home-terminal')).toBe('home-tab:home-leaf')
      await rig.finalize()
      expect(db.getMessageById(message!.id)?.sequence).toBe(message!.sequence)
    }
    const fresh = await physicalReload(rig)
    expect(savedIds(fresh)).toEqual([B])
    expect(await fresh.host.journalReads(C)).toBeDefined()
  }
)

it('preserves a workspace child draft arriving at retirement and does not close the existing Home', async () => {
  const rig = await nativeCloseoutFixture(true, 'workspace-mailbox')
  await rig.receipt()
  await rig.finish()
  rig.afterRequest((phase) => {
    if (phase === 'retire') {
      rig.drafts.set(C, 'Keep this private continuation')
      rig.client.intent(C)
    }
  })
  await rig.finalize()
  expect(rig.current().closeout?.state).not.toBe('closed')
  expect(rig.drafts.get(C)).toBe('Keep this private continuation')
  expect(rig.host.getSessionTabId(C)).not.toBeNull()
  expect(rig.runtime.getLiveTerminalPaneKey('fixture-home-terminal')).toBe('home-tab:home-leaf')
})

it('retries a workspace Run mailbox commit without another return after source projection fails', async () => {
  const rig = await nativeCloseoutFixture(true, 'workspace-mailbox')
  await rig.receipt()
  await rig.finish()
  const write = rig.owner.write.bind(rig.owner)
  let crashed = false
  vi.spyOn(rig.owner, 'write').mockImplementation(async (id, closeout) => {
    if (closeout.homeReturn && !crashed) {
      crashed = true
      throw new Error('after mailbox commit')
    }
    await write(id, closeout)
  })
  await rig.finalize()
  const db = rig.runtime.getOrchestrationDb()
  const sequence = db.getMessageById(`automation-result:${rig.runId}`)?.sequence
  expect(sequence).toBeDefined()
  expect(rig.current().closeout?.reason).toBe('return-failed')
  await rig.finalize()
  expect(rig.current().closeout?.state).toBe('closed')
  expect(db.getMessageById(`automation-result:${rig.runId}`)?.sequence).toBe(sequence)
  expect(rig.stop).toHaveBeenCalledTimes(1)
})

it('retains when the destination coordinator process changes at admission', async () => {
  const rig = await nativeCloseoutFixture(true, 'workspace-mailbox')
  await rig.receipt()
  await rig.finish()
  rig.afterRequest((phase) => {
    if (phase === 'prepare') {
      vi.mocked(rig.runtime.getTerminalProcessIncarnation).mockReturnValue('replacement-process')
    }
  })
  await rig.finalize()
  expect(rig.current().closeout?.reason).toBe('identity-changed')
  expect(rig.stop).toHaveBeenCalledTimes(0)
})

it('never acquires an existing Home through the workspace founding boundary and retains its original activation after policy replacement', async () => {
  const rig = await nativeCloseoutFixture(true, 'workspace-session')
  const acquire = vi.fn()
  await expect(
    agentLaunchSurfaceFactory(
      { runtime: rig.runtime, caller: { kind: 'local-cli' } },
      undefined,
      'native-fresh-test',
      false,
      undefined,
      { early: null, presentation: 'background' },
      acquire
    ).createStructuredSession({
      worktreeId: rig.workspace,
      agent: 'codex',
      sessionId: B,
      withoutPrompt: true
    })
  ).rejects.toThrow()
  expect(acquire).toHaveBeenCalledTimes(0)
  expect(rig.host.getSessionTabId(B)).not.toBeNull()
  rig.profile.updateAutomation(rig.current().automationId, { reuseSession: true })
  await rig.owner.configure(rig.current().automationId, true, () => {}, {
    kind: 'structured',
    sessionId: B
  })
  await rig.finalize()
  expect(rig.current().closeout?.reason).toBe('policy-disabled')
  expect(rig.stop).toHaveBeenCalledTimes(0)
})

it('can own a genuinely new workspace fallback even when reuse is preferred', async () => {
  const rig = await nativeCloseoutFixture(true, 'workspace-session', true)
  await rig.receipt()
  await rig.finish()
  await rig.finalize()
  expect(rig.current().closeout?.state).toBe('closed')
  expect(rig.host.getSessionTabId(B)).not.toBeNull()
})

it('retains unavailable workspace and terminal fallback markers without claiming fresh ownership', async () => {
  const rig = await nativeCloseoutFixture(true, 'workspace-session')
  const automation = rig.profile
    .listAutomations()
    .find((entry) => entry.id === rig.current().automationId)!
  const unavailable = rig.profile.createAutomationRun(
    automation,
    rig.current().createdAt + 1,
    'manual'
  )
  const birth = vi.fn()
  await expect(
    agentLaunchSurfaceFactory(
      { runtime: rig.runtime, caller: { kind: 'local-cli' } },
      undefined,
      'missing-workspace-test',
      false,
      undefined,
      { early: null, presentation: 'background' },
      birth
    ).createStructuredSession({
      worktreeId: 'missing-workspace',
      agent: 'codex',
      withoutPrompt: true
    })
  ).rejects.toThrow()
  expect(birth).toHaveBeenCalledTimes(0)
  expect(rig.owner.read(unavailable.id)?.closeout).toBeUndefined()
  expect(rig.owner.read(unavailable.id)?.receiptCloseRequested?.retentionReason).toBe(
    'fresh-local-ownership-unconfirmed-or-unsupported'
  )
  const terminal = rig.profile.createAutomationRun(
    automation,
    rig.current().createdAt + 1,
    'manual'
  )
  rig.profile.updateAutomationRun({
    runId: terminal.id,
    status: 'completed',
    sessionKind: 'terminal',
    terminalPaneKey: 'fallback-pane',
    terminalPtyId: 'fallback-pty'
  })
  expect(rig.owner.read(terminal.id)?.closeout).toBeUndefined()
  expect(rig.owner.read(terminal.id)?.receiptCloseRequested).toBeDefined()
  expect(rig.stop).toHaveBeenCalledTimes(0)
})

it('refuses automatic custody for a bot configured to reuse its existing Home', async () => {
  const rig = await nativeCloseoutFixture()
  rig.profile.updateAutomation(rig.current().automationId, {
    bot: { botId: rig.bot.id, runsIn: 'chat', resultsTo: 'chat' }
  })
  await expect(rig.owner.configure(rig.current().automationId, true, () => {})).rejects.toThrow(
    'fresh local'
  )
  await rig.receipt()
  await rig.finish()
  await rig.finalize()
  expect(rig.current().closeout?.state).not.toBe('closed')
  expect(rig.host.getSessionTabId(B)).not.toBeNull()
  expect(rig.stop).toHaveBeenCalledTimes(0)
})

it('retains protocol-v1 desktop replies even when they echo the correct lease token', async () => {
  const rig = await nativeCloseoutFixture(true, 'workspace-session')
  const surface = getRuntimeDesktopSurface()
  const original = surface.requestRenderer
  setRuntimeDesktopSurface({
    ...surface,
    requestRenderer: async <T extends RendererReply>(
      windowId: number,
      request: RendererRequest
    ): Promise<T> => Object.assign(await original<T>(windowId, request), { protocolVersion: 1 })
  })
  await rig.receipt()
  await rig.finish()
  await rig.finalize()
  expect(rig.current().closeout?.reason).toBe('input-custody-unavailable')
  expect(rig.stop).toHaveBeenCalledTimes(0)
})

it('reuses the durable return row after synchronous notification kickoff fails without stopping early', async () => {
  const rig = await nativeCloseoutFixture(true, 'workspace-mailbox')
  await rig.receipt()
  await rig.finish()
  vi.mocked(rig.runtime.notifyMessageArrived).mockImplementationOnce(() => {
    throw new Error('notification kickoff failed synchronously')
  })
  await rig.finalize()
  const db = rig.runtime.getOrchestrationDb()
  const message = db.getMessageById(`automation-result:${rig.runId}`)
  expect(message?.to_handle).toBe(`run:${rig.homeRun!.id}`)
  expect(rig.current().closeout?.reason).toBe('return-failed')
  expect(rig.current().closeout?.homeReturn).toBeUndefined()
  expect((await readAutomationCloseoutJournal(rig.host, rig.current()))?.returnError).toContain(
    'notification kickoff failed synchronously'
  )
  expect(rig.host.getSessionTabId(C)).not.toBeNull()
  expect(rig.stop).toHaveBeenCalledTimes(0)
  await rig.finalize()
  expect(rig.current().closeout?.state).toBe('closed')
  expect(rig.current().closeout?.homeReturn?.itemId).toBe(message?.id)
  expect(db.getMessageById(message!.id)?.sequence).toBe(message?.sequence)
  expect(rig.host.getSessionTabId(B)).not.toBeNull()
  expect(rig.stop).toHaveBeenCalledTimes(1)
})
