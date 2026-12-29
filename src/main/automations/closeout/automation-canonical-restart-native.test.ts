import { expect, it, vi } from 'vitest'
import { nativeCloseoutFixture, C } from './automation-native-closeout.test-fixture'
import { physicalReload } from '../../runtime/agent-session/lifecycle/structured-agent-session-tab-authority.test-support'
import {
  readAutomationCloseoutJournal,
  writeAutomationCloseoutJournal
} from './automation-closeout-journal'
import { RuntimeAutomationCloseout } from './runtime-automation-closeout'
import { AutomationService } from '../automation-service'
import {
  removeStructuredAgentSessionOrcaNote,
  writeStructuredAgentSessionOrcaNote
} from '../../native-chat/agent-session-wire/structured-agent-session-orca-note'

it.each([
  'activation-ahead',
  'dirty-ahead',
  'missing',
  'unreadable',
  'changed',
  'consistent'
] as const)(
  'reads canonical %s evidence before a new profile/host accepts projected closure',
  async (change) => {
    const rig = await nativeCloseoutFixture()
    await rig.receipt()
    await rig.finish()
    await rig.finalize()
    expect(rig.current().closeout?.state).toBe('closed')
    if (change.endsWith('ahead')) {
      await writeAutomationCloseoutJournal(rig.host, rig.current(), {
        ...rig.current().closeout!,
        state: 'retained',
        reason: 'personal-takeover',
        revoked: { reason: change, at: 1_800_000_000_000 }
      })
    } else if (change === 'missing') {
      await removeStructuredAgentSessionOrcaNote(rig.host, C, `automation-closeout:${rig.runId}`)
    }
    if (change === 'unreadable' || change === 'changed') {
      await writeStructuredAgentSessionOrcaNote(rig.host, C, `automation-closeout:${rig.runId}`, {
        kind: 'status',
        text: 'Unreadable custody evidence',
        automationCloseout: change === 'unreadable' ? null : rig.current().closeout,
        automationCloseoutSha256: 'changed-hash'
      })
    }
    expect(rig.current().closeout?.state).toBe('closed')
    const fresh = await physicalReload(rig)
    const service = new AutomationService(fresh.profile)
    const owner = new RuntimeAutomationCloseout(fresh.profile, fresh.runtime, service)
    fresh.runtime.automationCloseout = owner
    owner.recover()
    await service.runInAutomationLane(rig.current().automationId, async () => {})
    if (change === 'consistent') {
      expect(owner.read(rig.runId)?.closeout?.state).toBe('closed')
      expect(fresh.host.getSessionTabId(C)).toBeNull()
      expect(owner.revoked.has(C)).toBe(false)
    } else {
      await vi.waitFor(() => expect(fresh.host.getSessionTabId(C)).not.toBeNull())
      expect(owner.read(rig.runId)?.closeout?.state).not.toBe('closed')
      if (change.endsWith('ahead')) {
        expect(owner.read(rig.runId)?.closeout?.revoked?.reason).toBe(change)
      }
    }
    expect(rig.stop).toHaveBeenCalledTimes(1)
  }
)

it('reopens coherent retained custody when final closed journal commit precedes profile projection', async () => {
  const rig = await nativeCloseoutFixture()
  await rig.receipt()
  await rig.finish()
  const update = rig.owner.writer.updateRun.bind(rig.owner.writer)
  const projection = vi.spyOn(rig.owner.writer, 'updateRun').mockImplementation(async (input) => {
    if (input.closeout?.state === 'closed') {
      throw new Error('crash after final closed journal commit')
    }
    return update(input)
  })
  const failure = await rig.finalize().then(
    () => null,
    (error: unknown) => error
  )
  expect(failure, JSON.stringify(rig.current().closeout)).toMatchObject({
    message: 'crash after final closed journal commit'
  })
  projection.mockRestore()
  expect(rig.current().closeout?.state).toBe('close-pending')
  expect(rig.current().closeout?.close?.phase).toBe('retired')
  expect((await readAutomationCloseoutJournal(rig.host, rig.current()))?.state).toBe('closed')
  expect(rig.host.getSessionTabId(C)).toBeNull()
  expect(rig.stop).toHaveBeenCalledTimes(1)
  const fresh = await physicalReload(rig)
  const service = new AutomationService(fresh.profile)
  const owner = new RuntimeAutomationCloseout(fresh.profile, fresh.runtime, service)
  fresh.runtime.automationCloseout = owner
  const close = vi.spyOn(fresh.host, 'close')
  owner.recover()
  await service.runInAutomationLane(rig.current().automationId, async () => {})
  expect(owner.read(rig.runId)?.closeout?.state).toBe('close-pending')
  expect(fresh.host.getSessionTabId(C)).not.toBeNull()
  expect(owner.revoked.has(C)).toBe(true)
  expect(owner.read(rig.runId)?.closeout?.holdDetail).toBe(
    'canonical-closed-profile-not-closed-after-restart'
  )
  expect(await readAutomationCloseoutJournal(fresh.host, owner.read(rig.runId)!)).toEqual(
    owner.read(rig.runId)?.closeout
  )
  owner.noteSessionInput(C, 'later-personal-input')
  const { journal } = await fresh.host.conversation(C)
  await journal.queuedMessages.insert({
    messageId: 'later-personal-input',
    body: {
      kind: 'message',
      role: 'user',
      blocks: [{ type: 'text', text: 'Keep my continuation' }]
    },
    holdReason: 'personal-edit'
  })
  owner.reconcileDesktop(1, 'document-1')
  await service.runInAutomationLane(rig.current().automationId, async () => {})
  const input = await journal.reads.queue({
    kind: 'get',
    messageId: 'later-personal-input',
    facts: { reopenFloor: null }
  })
  expect(input.kind === 'get' && input.card?.body.blocks).toEqual([
    { type: 'text', text: 'Keep my continuation' }
  ])
  expect(fresh.host.getSessionTabId(C)).not.toBeNull()
  expect(owner.read(rig.runId)?.closeout?.state).not.toBe('closed')
  expect(close).toHaveBeenCalledTimes(0)
  expect(rig.stop).toHaveBeenCalledTimes(1)
})
