import { expect, it, vi } from 'vitest'
import { nativeCloseoutFixture, C } from './automation-native-closeout.test-fixture'
import { automationFinalTurn } from './automation-closeout-journal'
import { isOrcaSessionId } from '../../../shared/agent-session/identity/orca-session-address'

it.each(['result-mode', 'bot-identity'] as const)(
  'retains when %s changes after native ownership was stamped',
  async (changed) => {
    const rig = await nativeCloseoutFixture()
    await rig.receipt()
    await rig.finish()
    const botId = changed === 'bot-identity' ? 'replacement-bot' : rig.bot.id
    if (changed === 'bot-identity') {
      vi.mocked(rig.profile.getBots).mockReturnValue([rig.bot, { ...rig.bot, id: botId }])
    }
    rig.profile.updateAutomation(rig.current().automationId, {
      bot: { botId, runsIn: 'new', resultsTo: 'chat', letBotReact: changed === 'result-mode' }
    })
    await rig.finalize()
    expect(rig.current().closeout?.reason).toBe(
      changed === 'result-mode' ? 'policy-disabled' : 'identity-changed'
    )
    expect(rig.stop).toHaveBeenCalledTimes(0)
  }
)

it('requires matching owned death evidence even when legacy provider settlement reports stopped', async () => {
  const rig = await nativeCloseoutFixture()
  await rig.receipt()
  await rig.finish()
  const read = rig.host.deps.store.requireWritableRecord.bind(rig.host.deps.store)
  const observation = vi
    .spyOn(rig.host.deps.store, 'requireWritableRecord')
    .mockImplementation((id) => {
      const record = read(id)
      return id === C && record.lease.claimStatus === 'released'
        ? {
            ...record,
            lease: {
              ...record.lease,
              runtimeFence: rig.current().closeout!.binding.runtimeFence,
              deathEvidence: null
            }
          }
        : record
    })
  try {
    await rig.finalize()
    expect(rig.current().closeout?.state).toBe('close-pending')
    expect(rig.current().closeout?.holdDetail).toBe('owned-provider-exit-proof-unavailable')
    expect(rig.host.getSessionTabId(C)).not.toBeNull()
    expect(rig.stop).toHaveBeenCalledTimes(1)
  } finally {
    observation.mockRestore()
  }
})

it('does not issue Stop for a tab retired outside this automation intent', async () => {
  const rig = await nativeCloseoutFixture()
  await rig.receipt()
  await rig.finish()
  await rig.host.setSessionTabVisibility(C, false)
  await rig.finalize()
  expect(rig.current().closeout?.holdDetail).toBe('the-captured-native-tab-is-absent')
  expect(rig.stop).toHaveBeenCalledTimes(0)
})

it.each(['confirm', 'retire'] as const)(
  'reopens pending custody for native held input after Stop at %s',
  async (phase) => {
    const rig = await nativeCloseoutFixture()
    await rig.receipt()
    await rig.finish()
    let confirmations = 0,
      inserted = false
    rig.afterRequest(async (current) => {
      if (current === 'confirm') {
        confirmations++
      }
      if (inserted || current !== phase || (current === 'confirm' && confirmations !== 2)) {
        return
      }
      inserted = true
      await (
        await rig.host.conversation(C)
      ).journal.queuedMessages.insert({
        messageId: 'late-held-input',
        body: {
          kind: 'message',
          role: 'user',
          blocks: [{ type: 'text', text: 'Preserve late input' }]
        },
        holdReason: 'editing'
      })
    })
    await rig.finalize()
    await vi.waitFor(() =>
      expect(rig.current().closeout?.revoked?.reason).toBe('native-queued-or-held-input')
    )
    await vi.waitFor(() => expect(rig.host.getSessionTabId(C)).not.toBeNull())
    expect(rig.current().closeout?.state).not.toBe('closed')
    expect(rig.stop).toHaveBeenCalledTimes(1)
  }
)

it('retains held native queue input that arrives after Home commit and before Stop admission', async () => {
  const rig = await nativeCloseoutFixture()
  await rig.receipt()
  await rig.finish()
  const { journal } = await rig.host.conversation(C)
  rig.runtime.automationCloseout = null
  rig.afterRequest(async (phase) => {
    if (phase !== 'prepare') {
      return
    }
    await journal.queuedMessages.insert({
      messageId: 'held-personal-input',
      body: {
        kind: 'message',
        role: 'user',
        blocks: [{ type: 'text', text: 'Keep my queued input' }]
      },
      holdReason: 'personal-edit'
    })
  })
  await rig.finalize()
  expect(rig.stop).toHaveBeenCalledTimes(0)
  expect(rig.current().closeout?.state).not.toBe('closed')
  expect(rig.current().closeout?.holdDetail).toBe('native-input-custody-pending')
  const queued = await journal.reads.queue({
    kind: 'get',
    messageId: 'held-personal-input',
    facts: { reopenFloor: null }
  })
  expect(queued.kind === 'get' && queued.card?.body.blocks).toEqual([
    { type: 'text', text: 'Keep my queued input' }
  ])
})

it.each(['question', 'approval'] as const)(
  'retains an actionable native %s without changing the business result',
  async (kind) => {
    const rig = await nativeCloseoutFixture()
    await rig.receipt()
    await rig.finish()
    const { journal } = await rig.host.conversation(C)
    const turn = await automationFinalTurn(rig.host, rig.current().closeout!)
    if (!turn) {
      throw new Error('The provider turn must be committed.')
    }
    const resolution = {
      state: 'pending' as const,
      selectedOptionId: null,
      resolvedBy: null,
      resolvedAt: null
    }
    await journal.appendItem(
      { provider: 'orca', clientMessageId: `pending-${kind}` },
      kind === 'question'
        ? { kind, question: 'Continue?', options: [], resolution }
        : { kind, title: 'Approval', detail: null, options: [], resolution },
      {
        fence: rig.current().closeout!.binding.runtimeFence,
        turnScope: { kind: 'turn', turnItemId: turn.turnItemId }
      }
    )
    await rig.finalize()
    expect(rig.current().status).toBe('completed')
    expect(rig.current().closeout?.state).not.toBe('closed')
    expect(rig.stop).toHaveBeenCalledTimes(0)
  }
)

it.each(['fence', 'context', 'workspace', 'unreconciled'] as const)(
  'retains on native %s replacement before admission',
  async (changed) => {
    const rig = await nativeCloseoutFixture()
    await rig.receipt()
    await rig.finish()
    const read = rig.host.deps.store.requireWritableRecord.bind(rig.host.deps.store)
    const replacement = vi
      .spyOn(rig.host.deps.store, 'requireWritableRecord')
      .mockImplementation((id) => {
        const record = read(id)
        if (id !== C) {
          return record
        }
        return {
          ...record,
          location: {
            ...record.location,
            workspaceId:
              changed === 'workspace' ? 'replaced-workspace' : record.location.workspaceId
          },
          lease: {
            ...record.lease,
            runtimeFence: record.lease.runtimeFence + (changed === 'fence' ? 1 : 0),
            unreconciled: changed === 'unreconciled'
          },
          ...(changed === 'context'
            ? {
                providerContextBoundary: {
                  operationId: 'clear',
                  afterFence: record.lease.runtimeFence,
                  clearedAt: 1_800_000_000_001
                }
              }
            : {})
        }
      })
    await rig.finalize()
    expect(rig.current().closeout?.reason).toBe('identity-changed')
    expect(rig.stop).toHaveBeenCalledTimes(0)
    replacement.mockRestore()
  }
)

it('protects a session assigned a Home or coordinator role after birth', async () => {
  const rig = await nativeCloseoutFixture()
  await rig.receipt()
  await rig.finish()
  if (!isOrcaSessionId(C)) {
    throw new Error('A native UUID is required.')
  }
  rig.runtime.getOrchestrationDb().createRun({
    objective: 'Coordinator work',
    coordinatorHandle: null,
    coordinatorPaneKey: null,
    coordinatorOrcaSessionId: C
  })
  await rig.finalize()
  expect(rig.current().closeout?.reason).toBe('identity-changed')
  expect(rig.stop).toHaveBeenCalledTimes(0)
  vi.mocked(rig.profile.getBots).mockReturnValue([{ ...rig.bot, chatSessionId: C }])
  await rig.finalize()
  expect(rig.stop).toHaveBeenCalledTimes(0)
})
