import { expect, it, vi } from 'vitest'
import { writeFile } from 'node:fs/promises'
import { resultFileFixture } from './automation-result-file.test-fixture'
import { C } from './automation-native-closeout.test-fixture'
import { B } from '../../runtime/agent-session/lifecycle/structured-agent-session-tab-authority.test-support'
import { automationFinalTurn } from './automation-closeout-journal'
import { isOrcaSessionId } from '../../../shared/agent-session/identity/orca-session-address'

it.each(['prepare', 'retire'] as const)(
  'keeps private target input at %s while unrelated editing remains usable',
  async (at) => {
    const rig = await resultFileFixture()
    await rig.receipt()
    await rig.finish()
    let activated = false
    rig.afterRequest((phase) => {
      rig.drafts.set(B, 'Unrelated draft')
      expect(rig.client.intent(B)).toBe(false)
      if (phase === at) {
        rig.drafts.set(C, 'Preserve my private continuation')
        rig.client.intent(C, () => {
          activated = true
        })
      }
    })
    await rig.finalize()
    await vi.waitFor(() => expect(activated).toBe(true))
    expect(rig.current().closeout?.state).not.toBe('closed')
    expect(rig.drafts.get(C)).toBe('Preserve my private continuation')
    expect(rig.drafts.get(B)).toBe('Unrelated draft')
    expect(rig.host.getSessionTabId(C)).not.toBeNull()
    expect(rig.stop).toHaveBeenCalledTimes(at === 'prepare' ? 0 : 1)
  }
)

it('retains native held input arriving between original-file readback and stop admission', async () => {
  const rig = await resultFileFixture()
  await rig.receipt()
  await rig.finish()
  const { journal } = await rig.host.conversation(C)
  rig.afterRequest(async (phase) => {
    if (phase === 'prepare') {
      await journal.queuedMessages.insert({
        messageId: 'held-input',
        body: {
          kind: 'message',
          role: 'user',
          blocks: [{ type: 'text', text: 'Keep this input' }]
        },
        holdReason: 'editing'
      })
    }
  })
  await rig.finalize()
  expect(rig.stop).toHaveBeenCalledTimes(0)
  expect(rig.host.getSessionTabId(C)).not.toBeNull()
  const queued = await journal.reads.queue({
    kind: 'get',
    messageId: 'held-input',
    facts: { reopenFloor: null }
  })
  expect(queued.kind === 'get' && queued.card?.body.blocks).toEqual([
    { type: 'text', text: 'Keep this input' }
  ])
})

it.each(['question', 'approval', 'tool-call'] as const)(
  'does not retire a completed run with a still-open native %s',
  async (kind) => {
    const rig = await resultFileFixture()
    await rig.receipt()
    await rig.finish()
    const turn = await automationFinalTurn(rig.host, rig.current().closeout!)
    if (!turn) {
      throw new Error('The successful provider turn must exist.')
    }
    const resolution = {
      state: 'pending' as const,
      selectedOptionId: null,
      resolvedBy: null,
      resolvedAt: null
    }
    await (
      await rig.host.conversation(C)
    ).journal.appendItem(
      { provider: 'orca', clientMessageId: `pending-${kind}` },
      kind === 'question'
        ? { kind, question: 'Continue?', options: [], resolution }
        : kind === 'approval'
          ? { kind, title: 'Approval', detail: null, options: [], resolution }
          : { kind, callId: 'still-running', name: 'local-task', input: {}, state: 'running' },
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

it('retains an active child dispatch even after the parent result has been stored', async () => {
  const rig = await resultFileFixture()
  await rig.receipt()
  await rig.finish()
  if (!isOrcaSessionId(C)) {
    throw new Error('The native caller must be a UUID.')
  }
  const db = rig.runtime.getOrchestrationDb()
  const parent = db.createRun({
    objective: 'Fake child custody',
    coordinatorHandle: 'isolated-coordinator',
    coordinatorPaneKey: null,
    coordinatorOrcaSessionId: null
  })
  const task = db.createTask({ runId: parent.id, spec: 'Still running child work' })
  const dispatch = db.createDispatchContext({
    taskId: task.id,
    assigneeHandle: 'isolated-worker',
    creator: { kind: 'session', orcaSessionId: C },
    maxDepth: 4
  })
  expect(dispatch.status).toBe('dispatched')
  await rig.finalize()
  expect(rig.current().closeout?.reason).toBe('active-work')
  expect(rig.stop).toHaveBeenCalledTimes(0)
  expect(rig.host.getSessionTabId(C)).not.toBeNull()
})

it('reopens after original bytes change following stop and retries hide without another stop', async () => {
  const rig = await resultFileFixture()
  await rig.receipt()
  await rig.finish()
  let confirmations = 0
  rig.afterRequest(async (phase) => {
    if (phase === 'confirm' && ++confirmations === 2) {
      await writeFile(rig.path, `${rig.bytes} `)
    }
  })
  await rig.finalize()
  expect(rig.current().closeout?.reason).toBe('result-unavailable')
  expect(rig.current().closeout?.close?.phase).toBe('stopped')
  expect(rig.host.getSessionTabId(C)).not.toBeNull()
  expect(rig.stop).toHaveBeenCalledTimes(1)
  await writeFile(rig.path, rig.bytes)
  await rig.finalize()
  expect(rig.current().closeout?.state).toBe('closed')
  expect(rig.stop).toHaveBeenCalledTimes(1)
})

it('revokes close admission for a tool row committed after the successful final-turn join', async () => {
  const rig = await resultFileFixture()
  await rig.receipt()
  await rig.finish()
  rig.afterRequest(async (phase) => {
    if (phase === 'prepare') {
      const finalTurn = rig.current().closeout!.finalTurn!
      await (
        await rig.host.conversation(C)
      ).journal.appendItem(
        { provider: 'orca', clientMessageId: 'late-tool' },
        { kind: 'tool-call', callId: 'late-tool', name: 'local-task', input: {}, state: 'running' },
        {
          fence: rig.current().closeout!.binding.runtimeFence,
          turnScope: { kind: 'turn', turnItemId: finalTurn.turnItemId }
        }
      )
    }
  })
  await rig.finalize()
  expect(rig.current().closeout?.state).not.toBe('closed')
  expect(rig.stop).toHaveBeenCalledTimes(0)
  expect(rig.host.getSessionTabId(C)).not.toBeNull()
})
