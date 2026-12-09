import { expect, it, vi } from 'vitest'
import { resultFileFixture } from './automation-result-file.test-fixture'
import { C } from './automation-native-closeout.test-fixture'
import {
  B,
  physicalReload
} from '../../runtime/agent-session/lifecycle/structured-agent-session-tab-authority.test-support'
import { AutomationService } from '../automation-service'
import { RuntimeAutomationCloseout } from './runtime-automation-closeout'
import { readAutomationCloseoutJournal } from './automation-closeout-journal'

it.each(['receipt', 'intent', 'stopped', 'retired', 'closed'] as const)(
  'preserves original result and reopens uncertain input custody after physical reload at %s without repeating stop',
  async (phase) => {
    const rig = await resultFileFixture()
    const write = rig.owner.writer.updateRun.bind(rig.owner.writer)
    let crashed = false
    vi.spyOn(rig.owner.writer, 'updateRun').mockImplementation(async (input) => {
      const closeout = input.closeout
      const reached =
        phase === 'receipt'
          ? !!closeout?.receipt && !closeout.finalTurn
          : phase === 'closed'
            ? closeout?.state === 'closed'
            : closeout?.close?.phase === phase
      if (reached && !crashed) {
        crashed = true
        throw new Error('crash after canonical commit before profile projection')
      }
      return write(input)
    })
    if (phase === 'receipt') {
      await expect(rig.receipt()).rejects.toThrow('crash after canonical commit')
    } else {
      await rig.receipt()
      await rig.finish()
      await expect(rig.finalize()).rejects.toThrow('crash after canonical commit')
    }
    expect(crashed).toBe(true)
    expect(
      (await readAutomationCloseoutJournal(rig.host, rig.current()))?.receipt?.resultFile?.uri
    ).toBe(rig.uri)
    const fresh = await physicalReload(rig)
    const stops = rig.stop.mock.calls.length
    const service = new AutomationService(fresh.profile)
    const owner = new RuntimeAutomationCloseout(fresh.profile, fresh.runtime, service)
    fresh.runtime.automationCloseout = owner
    const close = vi.spyOn(fresh.host, 'close')
    owner.recover()
    await service.runInAutomationLane(rig.current().automationId, async () => {})
    expect(owner.read(rig.runId)?.closeout?.state).not.toBe('closed')
    expect(fresh.host.getSessionTabId(C)).not.toBeNull()
    expect(fresh.host.getSessionTabId(B)).not.toBeNull()
    expect(await fresh.host.journalReads(C)).toBeDefined()
    expect(owner.read(rig.runId)?.closeout?.receipt?.resultFile?.uri).toBe(rig.uri)
    expect(owner.revoked.has(C)).toBe(true)
    owner.noteSessionInput(C, 'recovered-input')
    const { journal } = await fresh.host.conversation(C)
    await journal.queuedMessages.insert({
      messageId: 'recovered-input',
      body: {
        kind: 'message',
        role: 'user',
        blocks: [{ type: 'text', text: 'Preserve continuation' }]
      },
      holdReason: 'editing'
    })
    const saved = await journal.reads.queue({
      kind: 'get',
      messageId: 'recovered-input',
      facts: { reopenFloor: null }
    })
    expect(saved.kind === 'get' && saved.card?.body.blocks).toEqual([
      { type: 'text', text: 'Preserve continuation' }
    ])
    expect(close).toHaveBeenCalledTimes(0)
    expect(rig.stop).toHaveBeenCalledTimes(stops)
  }
)
